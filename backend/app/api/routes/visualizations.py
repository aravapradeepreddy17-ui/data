import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException

from app.core.security import AuthenticatedUser, ensure_ownership, get_current_user
from app.repositories.store import BaseRepository, datasets_repo
from app.schemas.models import (
    AutoDashboardPlan,
    AutoDashboardRequest,
    AutoDashboardResponse,
    VisualizationRequest,
)
from app.services.execution_service import execute_auto_dashboard_plan
from app.services.gemini_service import (
    GeminiNotConfiguredError,
    create_auto_dashboard_plan,
    explain_auto_dashboard,
)
from app.services.rag_service import retrieve_dataset_context
from app.services.storage_service import load_dataset_dataframe
from app.services.visualization_service import generate_visualization_from_df

router = APIRouter(prefix="/visualizations", tags=["Visualizations"])
visualizations_repo = BaseRepository("visualizations")


@router.post("/generate")
async def generate_visualization(
    payload: VisualizationRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(payload.dataset_id), user.uid, "Dataset")
    version = payload.version if (payload.version == "cleaned" and record.get("cleaned_storage_path")) else record.get("active_version", "original")
    df = load_dataset_dataframe(record, version=version)

    try:
        spec = generate_visualization_from_df(df, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if not spec:
        raise HTTPException(status_code=400, detail="Could not generate a meaningful chart from the selected columns.")

    viz_id = f"viz_{uuid.uuid4().hex[:12]}"
    doc = {
        "visualization_id": viz_id,
        "user_id": user.uid,
        "dataset_id": payload.dataset_id,
        "spec": spec,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    visualizations_repo.create(viz_id, doc)
    return doc


@router.get("/{visualization_id}")
async def get_visualization(visualization_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    doc = ensure_ownership(visualizations_repo.get(visualization_id), user.uid, "Visualization")
    return doc


@router.post("/auto-dashboard", response_model=AutoDashboardResponse)
async def generate_auto_dashboard(
    payload: AutoDashboardRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(payload.dataset_id), user.uid, "Dataset")
    version = (
        payload.version
        if (payload.version == "cleaned" and record.get("cleaned_storage_path"))
        else record.get("active_version", "original")
    )
    df = load_dataset_dataframe(record, version=version)

    rag_chunks = retrieve_dataset_context(user.uid, payload.dataset_id, payload.question, top_k=6)
    rag_texts = [c.text for c in rag_chunks]

    try:
        plan = create_auto_dashboard_plan(
            question=payload.question,
            dataset_id=payload.dataset_id,
            schema_columns=record.get("schema_columns", []),
            rag_contexts=rag_texts,
            previous_plan=payload.previous_plan,
            conversation_history=payload.conversation_history,
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    exec_out = execute_auto_dashboard_plan(
        df=df,
        plan=plan,
        timezone_str=payload.timezone,
        custom_start=payload.custom_start_date,
        custom_end=payload.custom_end_date,
    )

    try:
        explanation = explain_auto_dashboard(
            question=payload.question,
            title=plan.title,
            resolved_date_range=exec_out["resolved_date_range"],
            kpis=exec_out["kpis"],
            charts_summary=[{"title": c["title"], "rows": c["data"][:10]} for c in exec_out["charts"]],
            tables_summary=[{"title": t["title"], "rows": t["rows"][:10]} for t in exec_out["tables"]],
            unsupported_notes=exec_out["unsupported_notes"],
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    return AutoDashboardResponse(
        dataset_id=payload.dataset_id,
        question=payload.question,
        title=plan.title,
        description=plan.description,
        resolved_date_range=exec_out["resolved_date_range"],
        applied_filters=exec_out["applied_filters"],
        kpis=exec_out["kpis"],
        charts=exec_out["charts"],
        tables=exec_out["tables"],
        insights=explanation.key_findings,
        summary_explanation=explanation.direct_answer,
        unsupported_notes=exec_out["unsupported_notes"],
        suggested_followups=explanation.suggested_followups,
        plan=plan.model_dump(),
        matched_rows=exec_out["matched_rows"],
        total_rows=exec_out["total_rows"],
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


@router.post("/auto-dashboard/execute", response_model=AutoDashboardResponse)
async def execute_auto_dashboard_endpoint(
    dataset_id: str,
    plan: AutoDashboardPlan,
    tz: str = "UTC",
    version: str = "original",
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    ver = version if (version == "cleaned" and record.get("cleaned_storage_path")) else record.get("active_version", "original")
    df = load_dataset_dataframe(record, version=ver)
    exec_out = execute_auto_dashboard_plan(df=df, plan=plan, timezone_str=tz)

    return AutoDashboardResponse(
        dataset_id=dataset_id,
        question=plan.title,
        title=plan.title,
        description=plan.description,
        resolved_date_range=exec_out["resolved_date_range"],
        applied_filters=exec_out["applied_filters"],
        kpis=exec_out["kpis"],
        charts=exec_out["charts"],
        tables=exec_out["tables"],
        insights=[f"{k['label']}: {k['value']}" for k in exec_out["kpis"]],
        summary_explanation=f"Executed dashboard '{plan.title}' on {exec_out['matched_rows']} matching rows.",
        unsupported_notes=exec_out["unsupported_notes"],
        suggested_followups=[],
        plan=plan.model_dump(),
        matched_rows=exec_out["matched_rows"],
        total_rows=exec_out["total_rows"],
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
