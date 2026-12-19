import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import get_settings
from app.core.security import AuthenticatedUser, ensure_ownership, get_current_user
from app.repositories.store import analyses_repo, conversations_repo, datasets_repo, messages_repo
from app.schemas.models import (
    AnalysisChatRequest,
    AnalysisExecuteRequest,
    AnalysisResult,
    AutoDashboardPlan,
)
from app.services.execution_service import (
    compute_kpis_for_df,
    execute_analysis_plan,
    execute_auto_dashboard_plan,
)
from app.services.gemini_service import (
    GeminiNotConfiguredError,
    create_analysis_plan,
    create_auto_dashboard_plan,
    explain_analysis_result,
    explain_auto_dashboard,
)
from app.services.rag_service import retrieve_dataset_context
from app.services.storage_service import load_dataset_dataframe
from app.services.visualization_service import build_visualization_for_plan

router = APIRouter(prefix="/analysis", tags=["AI Analysis"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/chat", response_model=AnalysisResult)
async def chat_analysis(payload: AnalysisChatRequest, user: AuthenticatedUser = Depends(get_current_user)):
    record = ensure_ownership(datasets_repo.get(payload.dataset_id), user.uid, "Dataset")

    if payload.request_id:
        existing_analyses = analyses_repo.list_by_filters({"user_id": user.uid, "request_id": payload.request_id})
        if existing_analyses:
            return AnalysisResult(**existing_analyses[0])

    conv_id = payload.conversation_id
    if conv_id:
        conv = ensure_ownership(conversations_repo.get(conv_id), user.uid, "Conversation")
    else:
        conv_id = f"conv_{uuid.uuid4().hex[:12]}"
        conv = conversations_repo.create(
            conv_id,
            {
                "conversation_id": conv_id,
                "user_id": user.uid,
                "dataset_id": payload.dataset_id,
                "title": payload.question[:80],
                "created_at": _now(),
            },
        )

    history = messages_repo.list_by_field("conversation_id", conv_id, order_by="created_at", descending=False)
    user_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    messages_repo.create(
        user_msg_id,
        {
            "message_id": user_msg_id,
            "conversation_id": conv_id,
            "role": "user",
            "message": payload.question,
            "analysis_id": None,
            "created_at": _now(),
        },
    )

    rag_chunks = retrieve_dataset_context(user.uid, payload.dataset_id, payload.question, top_k=6)
    rag_texts = [c.text for c in rag_chunks]

    # Check if this is a dashboard request or a follow-up to an existing dashboard in this conversation
    q_lower = payload.question.lower()
    prev_dashboard_plan: AutoDashboardPlan | None = None
    for m in reversed(history):
        if m.get("role") == "assistant" and m.get("analysis_id"):
            prev_anl = analyses_repo.get(m["analysis_id"])
            if prev_anl and isinstance(prev_anl.get("dashboard"), dict) and prev_anl["dashboard"].get("plan_used"):
                try:
                    prev_dashboard_plan = AutoDashboardPlan.model_validate(prev_anl["dashboard"]["plan_used"])
                except Exception:
                    prev_dashboard_plan = None
                break

    wants_dashboard = (
        "dashboard" in q_lower
        or (prev_dashboard_plan is not None and any(k in q_lower for k in ("filter", "only", "compare", "change", "month", "week", "category", "branch", "top ")))
    )

    analysis_id = f"anl_{uuid.uuid4().hex[:12]}"
    version = payload.version if (payload.version == "cleaned" and record.get("cleaned_storage_path")) else record.get("active_version", "original")
    df = load_dataset_dataframe(record, version=version)

    if wants_dashboard:
        settings = get_settings()
        try:
            dash_plan = create_auto_dashboard_plan(
                question=payload.question,
                dataset_id=payload.dataset_id,
                schema_columns=record.get("schema_columns", []),
                rag_contexts=rag_texts,
                previous_plan=prev_dashboard_plan,
                conversation_history=[{"role": m["role"], "message": m["message"]} for m in history],
            )
        except GeminiNotConfiguredError as exc:
            raise HTTPException(status_code=503, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc))

        exec_out = execute_auto_dashboard_plan(df, dash_plan, timezone_str=settings.APP_TIMEZONE)
        charts_summary = [{"title": c["title"], "rows": c["data"][:10]} for c in exec_out["charts"]]
        tables_summary = [{"title": t["title"], "rows": t["rows"][:10]} for t in exec_out["tables"]]
        explanation = explain_auto_dashboard(
            question=payload.question,
            title=dash_plan.title,
            resolved_date_range=exec_out["resolved_date_range"],
            kpis=exec_out["kpis"],
            charts_summary=charts_summary,
            tables_summary=tables_summary,
            unsupported_notes=exec_out["unsupported_notes"],
        )

        res_obj = AnalysisResult(
            analysis_id=analysis_id,
            conversation_id=conv_id,
            dataset_id=payload.dataset_id,
            question=payload.question,
            intent="dashboard",
            structured_plan=dash_plan.model_dump(),
            direct_answer=explanation.direct_answer,
            key_findings=explanation.key_findings,
            methodology=explanation.methodology or dash_plan.description,
            additional_insights=explanation.additional_insights,
            suggested_followups=explanation.suggested_followups,
            kpis=exec_out["kpis"],
            charts=exec_out["charts"],
            show_table=len(exec_out["tables"]) > 0,
            dashboard={
                "title": dash_plan.title,
                "description": dash_plan.description,
                "resolved_date_range": exec_out["resolved_date_range"],
                "applied_filters": exec_out["applied_filters"],
                "tables": exec_out["tables"],
                "unsupported_notes": exec_out["unsupported_notes"],
                "matched_rows": exec_out["matched_rows"],
                "total_rows": exec_out["total_rows"],
                "plan_used": dash_plan.model_dump(),
            },
            rag_context_used=rag_texts,
            status="success",
            created_at=_now(),
        )
        analyses_repo.create(analysis_id, {**res_obj.model_dump(), "user_id": user.uid, "request_id": payload.request_id})
        ai_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        messages_repo.create(
            ai_msg_id,
            {
                "message_id": ai_msg_id,
                "conversation_id": conv_id,
                "role": "assistant",
                "message": res_obj.direct_answer,
                "analysis_id": analysis_id,
                "created_at": _now(),
            },
        )
        return res_obj

    try:
        plan = create_analysis_plan(
            question=payload.question,
            dataset_id=payload.dataset_id,
            schema_columns=record.get("schema_columns", []),
            rag_contexts=rag_texts,
            conversation_history=[{"role": m["role"], "message": m["message"]} for m in history],
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    if plan.operation == "unsupported":
        res_obj = AnalysisResult(
            analysis_id=analysis_id,
            conversation_id=conv_id,
            dataset_id=payload.dataset_id,
            question=payload.question,
            intent=plan.intent,
            structured_plan=plan.model_dump(),
            direct_answer=plan.limitation_reason or "This question cannot be answered from the available dataset columns.",
            key_findings=[],
            methodology="Schema validation rejected unsupported operation.",
            rag_context_used=rag_texts,
            status="insufficient_data",
            created_at=_now(),
        )
        analyses_repo.create(analysis_id, {**res_obj.model_dump(), "user_id": user.uid, "request_id": payload.request_id})
        ai_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
        messages_repo.create(
            ai_msg_id,
            {
                "message_id": ai_msg_id,
                "conversation_id": conv_id,
                "role": "assistant",
                "message": res_obj.direct_answer,
                "analysis_id": analysis_id,
                "created_at": _now(),
            },
        )
        return res_obj

    try:
        records, cols, summary_metrics = execute_analysis_plan(df, plan)
    except ValueError as exc:
        res_obj = AnalysisResult(
            analysis_id=analysis_id,
            conversation_id=conv_id,
            dataset_id=payload.dataset_id,
            question=payload.question,
            intent=plan.intent,
            structured_plan=plan.model_dump(),
            direct_answer=f"Analysis could not be executed: {exc}",
            rag_context_used=rag_texts,
            status="failed",
            error_message=str(exc),
            created_at=_now(),
        )
        analyses_repo.create(analysis_id, {**res_obj.model_dump(), "user_id": user.uid, "request_id": payload.request_id})
        return res_obj

    viz_spec = build_visualization_for_plan(plan.visualization, records) if plan.visualization else None
    kpis_out = compute_kpis_for_df(df, plan.kpis) if plan.kpis else []
    charts_out = [{"title": viz_spec.get("title") or plan.explanation, "spec": viz_spec}] if viz_spec else []
    show_table = bool(plan.show_table or (not viz_spec and not kpis_out))

    try:
        explanation = explain_analysis_result(payload.question, plan, records, summary_metrics, rag_texts)
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    res_obj = AnalysisResult(
        analysis_id=analysis_id,
        conversation_id=conv_id,
        dataset_id=payload.dataset_id,
        question=payload.question,
        intent=plan.intent,
        structured_plan=plan.model_dump(),
        direct_answer=explanation.direct_answer,
        key_findings=explanation.key_findings,
        methodology=explanation.methodology or plan.explanation,
        additional_insights=explanation.additional_insights,
        suggested_followups=explanation.suggested_followups,
        data=records,
        columns=cols,
        summary_metrics=summary_metrics,
        kpis=kpis_out,
        charts=charts_out,
        show_table=show_table,
        visualization=viz_spec,
        rag_context_used=rag_texts,
        status="success",
        created_at=_now(),
    )
    analyses_repo.create(analysis_id, {**res_obj.model_dump(), "user_id": user.uid})

    ai_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
    messages_repo.create(
        ai_msg_id,
        {
            "message_id": ai_msg_id,
            "conversation_id": conv_id,
            "role": "assistant",
            "message": res_obj.direct_answer,
            "analysis_id": analysis_id,
            "created_at": _now(),
        },
    )
    return res_obj


@router.post("/execute", response_model=AnalysisResult)
async def execute_plan_endpoint(payload: AnalysisExecuteRequest, user: AuthenticatedUser = Depends(get_current_user)):
    record = ensure_ownership(datasets_repo.get(payload.dataset_id), user.uid, "Dataset")
    version = payload.version if (payload.version == "cleaned" and record.get("cleaned_storage_path")) else record.get("active_version", "original")
    df = load_dataset_dataframe(record, version=version)

    analysis_id = f"anl_{uuid.uuid4().hex[:12]}"
    try:
        records, cols, summary_metrics = execute_analysis_plan(df, payload.plan)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    viz_spec = build_visualization_for_plan(payload.plan.visualization, records) if payload.plan.visualization else None
    res_obj = AnalysisResult(
        analysis_id=analysis_id,
        dataset_id=payload.dataset_id,
        question=payload.question or payload.plan.explanation or payload.plan.operation,
        intent=payload.plan.intent,
        structured_plan=payload.plan.model_dump(),
        direct_answer=payload.plan.explanation or f"Executed {payload.plan.operation} on {len(df)} rows.",
        key_findings=[f"{k}: {v}" for k, v in list(summary_metrics.items())[:5]],
        methodology=f"Deterministic Pandas execution of '{payload.plan.operation}'.",
        data=records,
        columns=cols,
        summary_metrics=summary_metrics,
        visualization=viz_spec,
        llm_provider="none",
        status="success",
        created_at=_now(),
    )
    analyses_repo.create(analysis_id, {**res_obj.model_dump(), "user_id": user.uid})
    return res_obj


@router.get("/history")
async def get_analysis_history(
    dataset_id: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
):
    if dataset_id:
        items = analyses_repo.list_by_filters({"user_id": user.uid, "dataset_id": dataset_id})
    else:
        items = analyses_repo.list_by_field("user_id", user.uid)
    return {"analyses": items}


@router.get("/conversations")
async def list_conversations(
    dataset_id: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
):
    if dataset_id:
        items = conversations_repo.list_by_filters({"user_id": user.uid, "dataset_id": dataset_id})
    else:
        items = conversations_repo.list_by_field("user_id", user.uid)
    return {"conversations": items}


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    conv = ensure_ownership(conversations_repo.get(conversation_id), user.uid, "Conversation")
    msgs = messages_repo.list_by_field("conversation_id", conversation_id, order_by="created_at", descending=False)
    enriched = []
    for m in msgs:
        item = dict(m)
        if m.get("analysis_id"):
            anl = analyses_repo.get(m["analysis_id"])
            if anl and anl.get("user_id") == user.uid:
                item["analysis"] = anl
        enriched.append(item)
    return {"conversation": conv, "messages": enriched}


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    ensure_ownership(conversations_repo.get(conversation_id), user.uid, "Conversation")
    msgs = messages_repo.list_by_field("conversation_id", conversation_id)
    for m in msgs:
        messages_repo.delete(m["message_id"])
    conversations_repo.delete(conversation_id)
    return {"deleted": True, "conversation_id": conversation_id}


@router.get("/{analysis_id}")
async def get_analysis(analysis_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    record = ensure_ownership(analyses_repo.get(analysis_id), user.uid, "Analysis")
    return record


@router.delete("/{analysis_id}")
async def delete_analysis(analysis_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    ensure_ownership(analyses_repo.get(analysis_id), user.uid, "Analysis")
    analyses_repo.delete(analysis_id)
    return {"deleted": True, "analysis_id": analysis_id}
