import json
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.logging import logger
from app.schemas.models import AnalysisPlan, AutoDashboardPlan


class GeminiNotConfiguredError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or placeholder."""


def _format_gemini_error(exc: Exception, model_name: str) -> str:
    msg = str(exc)
    lower = msg.lower()
    if "401" in msg or "unauthenticated" in lower or "api key not valid" in lower:
        return "Gemini API authentication failed (401). Please check GEMINI_API_KEY."
    if "403" in msg or "permission_denied" in lower or "permission denied" in lower:
        return "Gemini API permission denied (403). Verify API key access and billing/project permissions."
    if "404" in msg or "not_found" in lower:
        return f"Gemini model '{model_name}' was not found or is unavailable (404)."
    if "429" in msg or "resource_exhausted" in lower or "rate limit" in lower or "quota" in lower:
        return "Gemini API rate limit or quota exceeded (429). Please wait a moment and try again."
    if "timeout" in lower or "timed out" in lower:
        return "Gemini API request timed out. Please try again."
    if "503" in msg or "unavailable" in lower:
        return "Gemini API service is temporarily unavailable (503). Please try again shortly."
    if "500" in msg or "internal" in lower:
        return "Gemini API encountered an internal error (500). Please try again."
    if "400" in msg or "invalid_argument" in lower:
        return f"Invalid request sent to Gemini API (400): {msg}"
    return f"Failed to generate analysis plan from Gemini: {msg}"


class ExplanationPayload(BaseModel):
    direct_answer: str
    key_findings: List[str] = Field(default_factory=list)
    methodology: str = ""
    additional_insights: List[str] = Field(default_factory=list)
    suggested_followups: List[str] = Field(default_factory=list)


def _get_gemini_client():
    settings = get_settings()
    if not settings.gemini_configured:
        raise GeminiNotConfiguredError(
            "GEMINI_API_KEY is not configured. Set a valid GEMINI_API_KEY in your .env file to use the AI Data Analyst."
        )
    from google import genai

    return genai.Client(api_key=settings.GEMINI_API_KEY), settings.GEMINI_MODEL


def _current_date_context() -> str:
    settings = get_settings()
    if settings.REFERENCE_DATE.strip():
        try:
            today = date.fromisoformat(settings.REFERENCE_DATE.strip())
        except ValueError:
            today = datetime.now(ZoneInfo("UTC")).date()
    else:
        try:
            tz = ZoneInfo(settings.APP_TIMEZONE)
        except Exception:
            tz = ZoneInfo("UTC")
        today = datetime.now(tz).date()
    return f"{today.isoformat()} ({today.strftime('%A')}), Timezone: {settings.APP_TIMEZONE} (week starts Monday)"


def create_analysis_plan(
    question: str,
    dataset_id: str,
    schema_columns: List[Dict[str, Any]],
    rag_contexts: List[str],
    conversation_history: Optional[List[Dict[str, str]]] = None,
) -> AnalysisPlan:
    client, model_name = _get_gemini_client()

    history_text = ""
    if conversation_history:
        recent = conversation_history[-6:]
        history_text = "\n".join(f"{m['role'].upper()}: {m['message']}" for m in recent)

    schema_text = json.dumps(schema_columns, indent=2)
    rag_text = "\n---\n".join(rag_contexts) if rag_contexts else "No extra context retrieved."

    prompt = f"""You are a senior data analyst and query planner.
Convert the user's natural-language question into a strict JSON AnalysisPlan.

CURRENT REFERENCE DATE: {_current_date_context()}

RULES:
1. Only use column names that EXACTLY match the dataset schema below.
2. Never invent columns or values.
3. If the question cannot be answered from the available columns, set intent="unsupported", operation="unsupported", and explain why in limitation_reason.
4. For aggregation/group_by/top_n/bottom_n/period_comparison, metric output column names follow the pattern "<column>_<aggregation>" (e.g., "Sales_Amount_sum"). Use that exact pattern in sort.column or visualization.y if referencing the aggregated metric.
5. For "Which <category> generates the highest <metric>?" or "Show total <metric> by <category>", ALWAYS use operation="group_by" (NOT "aggregate"), set group_by=[<category>], metrics=[{{"column": <metric>, "aggregation": "sum"}}], sort={{"column": "<metric>_sum", "order": "descending"}}, and visualization={{"type": "bar", "x": <category>, "y": "<metric>_sum", "title": "..."}} so all categories are returned for the chart and the winner is first.
6. For "top N" questions (e.g. "top five selling books"), use operation="top_n", limit=N, group_by=[<item_col>], metrics=[{{"column": <metric>, "aggregation": "sum"}}], and visualization={{"type": "bar", "x": <item_col>, "y": "<metric>_sum", "title": "..."}}.
7. For relative time expressions ("today", "yesterday", "this week", "last week", "this month", "last month", "last 7 days", "last 30 days", "this quarter", "this year"), NEVER return "unsupported" if a date column exists in the schema! Set date_range={{"preset": "<preset>", "date_column": "<date_col>"}}.
8. For period-over-period comparisons (e.g., "Compare this week's sales with last week"), use operation="period_comparison", date_column="<date_col>", date_range={{"preset": "this_week", "date_column": "<date_col>"}}, compare_date_range={{"preset": "last_week", "date_column": "<date_col>"}}, metrics=[{{"column": <sales_col>, "aggregation": "sum"}}], and visualization={{"type": "bar", "x": "period", "y": "<sales_col>_sum", "title": "..."}}.
9. For date_trend (e.g., "daily revenue for this week"), set date_granularity="day", date_range={{"preset": "this_week", "date_column": "<date_col>"}}, and use "period" for visualization.x.
10. VISUALIZATION SELECTION RULES (choose the most informative chart; tables are OPTIONAL, set show_table=false unless the user explicitly asks for a table or record-level breakdown):
   - Ranking ("top N", "bottom N", "highest/lowest N"): use operation="top_n" (or "bottom_n"), visualization.type="horizontal_bar", x=<item/category>, y=<metric>_sum.
   - Time-series ("daily", "weekly", "monthly", "trends", "over the last N days"): use operation="date_trend", visualization.type="line" (or "area" for cumulative/volume), x="period", y=<metric>_sum.
   - Category comparisons ("which category...", "compare revenue across...", "sales by..."): use operation="group_by", visualization.type="bar" (or "horizontal_bar" for long names), x=<category>, y=<metric>_sum.
   - Percentage / Distribution ("distribution", "percentage", "share", "payment-mode"): use operation="percentage_share" or "group_by", visualization.type="donut" (or "pie"), x=<category>, y=<metric>_sum.
   - Two-period comparisons ("compare this week with last week"): use operation="period_comparison", visualization.type="grouped_bar", x="period", y=<metric>_sum, and populate kpis for each period if helpful.
   - Relationship analysis ("related", "correlation", "compare X and Y"): use operation="head", columns=[X, Y], limit=200, visualization.type="scatter", x=X, y=Y.
   - Single numerical questions ("what is total revenue?", "how many books were sold?"): use operation="aggregate", populate kpis=[...], set visualization.type="none", show_table=false.
   - Multi-metric / dashboard requests ("create a complete ... dashboard", "show this week's total book sales and revenue"): set is_dashboard=true.
11. Choose visualization.type from ("bar", "horizontal_bar", "line", "area", "pie", "donut", "scatter", "histogram", "box", "heatmap", "correlation", "stacked_bar", "grouped_bar", or "none").

DATASET ID: {dataset_id}
SCHEMA:
{schema_text}

RETRIEVED RAG CONTEXT:
{rag_text}

RECENT CONVERSATION:
{history_text or "None"}

USER QUESTION:
{question}
"""

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": AnalysisPlan,
                "temperature": 0.1,
            },
        )
        raw_text = response.text or "{}"
        plan = AnalysisPlan.model_validate_json(raw_text)
        plan.dataset_id = dataset_id
        return plan
    except GeminiNotConfiguredError:
        raise
    except Exception as exc:
        logger.error("Gemini planning error (model=%s): %s", model_name, type(exc).__name__)
        raise RuntimeError(_format_gemini_error(exc, model_name)) from exc


def explain_analysis_result(
    question: str,
    plan: AnalysisPlan,
    records: List[Dict[str, Any]],
    summary_metrics: Dict[str, Any],
    rag_contexts: List[str],
) -> ExplanationPayload:
    client, model_name = _get_gemini_client()

    sample_records = records[:30]
    prompt = f"""You are an enterprise AI Data Analyst.
Explain the verified Python/Pandas execution results for the user's question.

STRICT RULES:
1. Base EVERY number, percentage, category, and finding strictly on the COMPUTED DATA and SUMMARY METRICS below.
2. NEVER invent, extrapolate, or hallucinate numbers not present in the computed results.
3. Clearly distinguish exact calculations from qualitative observations.
4. Provide 2-3 relevant suggested follow-up questions grounded in the dataset schema.

USER QUESTION:
{question}

EXECUTED PLAN:
{plan.model_dump_json(indent=2)}

SUMMARY METRICS:
{json.dumps(summary_metrics, indent=2, default=str)}

COMPUTED DATA (up to 30 rows shown):
{json.dumps(sample_records, indent=2, default=str)}

DATASET CONTEXT:
{chr(10).join(rag_contexts[:3])}
"""

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": ExplanationPayload,
                "temperature": 0.2,
            },
        )
        raw_text = response.text or "{}"
        return ExplanationPayload.model_validate_json(raw_text)
    except GeminiNotConfiguredError:
        raise
    except Exception as exc:
        logger.error("Gemini explanation error: %s", exc)
        return ExplanationPayload(
            direct_answer=f"Analysis executed successfully ({plan.operation}). See the computed table and summary metrics below.",
            key_findings=[f"{k}: {v}" for k, v in list(summary_metrics.items())[:5]],
            methodology=plan.explanation or f"Executed {plan.operation} using Pandas.",
            additional_insights=[],
            suggested_followups=[],
        )


def create_auto_dashboard_plan(
    question: str,
    dataset_id: str,
    schema_columns: List[Dict[str, Any]],
    rag_contexts: List[str],
    previous_plan: Optional[AutoDashboardPlan] = None,
    conversation_history: Optional[List[Dict[str, str]]] = None,
) -> AutoDashboardPlan:
    client, model_name = _get_gemini_client()

    schema_text = json.dumps(schema_columns, indent=2)
    rag_text = "\n---\n".join(rag_contexts) if rag_contexts else "No extra context retrieved."
    prev_text = previous_plan.model_dump_json(indent=2) if previous_plan else "None"
    hist_text = (
        "\n".join(f"{m['role'].upper()}: {m['message']}" for m in conversation_history[-6:])
        if conversation_history
        else "None"
    )

    prompt = f"""You are a senior BI Architect and Data Analyst.
Design a complete, accurate analytical dashboard (`AutoDashboardPlan`) for the user's natural-language request.

CURRENT REFERENCE DATE: {_current_date_context()}

STRICT RULES:
1. Only use column names that EXACTLY match the dataset schema below (respecting semantic_type and domain_role).
2. NEVER invent columns or fabricate metrics. If a requested metric is NOT supported by any column in the dataset, omit it from `kpis`/`widgets` and explain the gap in `unsupported_notes`.
3. Do NOT assume Sales_Amount is cash inflow or Purchase_Amount is stock inflow unless explicitly supported by column names or Transaction_Type values.
4. For time-based questions ("today", "yesterday", "this week", "last week", "this month", "last month", "this quarter", "this year", "last 7 days", "last 30 days"), set `date_range.preset` and `date_range.date_column` to the matching date column.
5. If `previous_plan` is provided (follow-up question), preserve its existing `date_range`, `global_filters`, `kpis`, and `widgets` unless the user explicitly asks to change, filter, or replace them, and add/modify what the follow-up requests.
6. Include:
   - 2 to 6 meaningful `kpis` (using exact columns and aggregations).
   - 2 to 6 `widgets` with `widget_type="chart"` (choosing appropriate chart types: line/area for trends, bar for category/branch comparisons, horizontal_bar for top-N rankings, grouped_bar/stacked_bar for inflow vs outflow or period comparisons, donut/pie for payment/category shares, scatter/histogram/heatmap where relevant).
   - Optionally 0 to 2 `widgets` with `widget_type="table"` only when a summary breakdown adds value.
7. In every widget's `plan`, set `dataset_id` to "{dataset_id}". For `group_by`/`top_n`, metric output columns are named "<column>_<aggregation>". For `date_trend`, the time column is named "period".

DATASET ID: {dataset_id}
SCHEMA (with domain_role hints):
{schema_text}

RETRIEVED RAG CONTEXT:
{rag_text}

PREVIOUS DASHBOARD PLAN (for follow-up context):
{prev_text}

RECENT CONVERSATION:
{hist_text}

USER REQUEST:
{question}
"""

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": AutoDashboardPlan,
                "temperature": 0.1,
            },
        )
        raw_text = response.text or "{}"
        plan = AutoDashboardPlan.model_validate_json(raw_text)
        for w in plan.widgets:
            w.plan.dataset_id = dataset_id
        return plan
    except GeminiNotConfiguredError:
        raise
    except Exception as exc:
        logger.error("Gemini auto-dashboard planning error (model=%s): %s", model_name, type(exc).__name__)
        raise RuntimeError(_format_gemini_error(exc, model_name)) from exc


def explain_auto_dashboard(
    question: str,
    title: str,
    resolved_date_range: Optional[Dict[str, Any]],
    kpis: List[Dict[str, Any]],
    charts_summary: List[Dict[str, Any]],
    tables_summary: List[Dict[str, Any]],
    unsupported_notes: List[str],
) -> ExplanationPayload:
    client, model_name = _get_gemini_client()

    prompt = f"""You are an enterprise AI Data Analyst.
Summarize the generated analytical dashboard using ONLY the verified Pandas results below.

STRICT RULES:
1. Every number, percentage, and ranking MUST come from the computed KPIs, charts, and tables below.
2. NEVER invent values.
3. Mention the exact date range if one was applied.
4. Suggest 3 helpful follow-up questions (e.g., filtering by a category, comparing with last week, adding a breakdown).

USER QUESTION: {question}
DASHBOARD TITLE: {title}
DATE RANGE: {json.dumps(resolved_date_range, default=str)}
COMPUTED KPIs: {json.dumps(kpis, indent=2, default=str)}
COMPUTED CHARTS (sample): {json.dumps(charts_summary, indent=2, default=str)}
COMPUTED TABLES (sample): {json.dumps(tables_summary, indent=2, default=str)}
UNSUPPORTED NOTES: {json.dumps(unsupported_notes)}
"""

    try:
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config={
                "response_mime_type": "application/json",
                "response_schema": ExplanationPayload,
                "temperature": 0.2,
            },
        )
        return ExplanationPayload.model_validate_json(response.text or "{}")
    except GeminiNotConfiguredError:
        raise
    except Exception as exc:
        logger.warning("Gemini dashboard explanation fallback: %s", exc)
        return ExplanationPayload(
            direct_answer=f"Generated '{title}' with {len(kpis)} KPIs and {len(charts_summary)} charts.",
            key_findings=[f"{k['label']}: {k['value']}" for k in kpis[:5]],
            methodology="Deterministic Pandas calculations from uploaded dataset.",
            additional_insights=unsupported_notes,
            suggested_followups=[],
        )
