import uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

from app.core.security import AuthenticatedUser, ensure_ownership, get_current_user
from app.repositories.store import analyses_repo, datasets_repo, reports_repo
from app.schemas.models import ReportGenerateRequest
from app.services.report_service import create_report_file
from app.services.storage_service import load_dataset_dataframe

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.post("/generate", status_code=status.HTTP_201_CREATED)
async def generate_report(payload: ReportGenerateRequest, user: AuthenticatedUser = Depends(get_current_user)):
    ds = ensure_ownership(datasets_repo.get(payload.dataset_id), user.uid, "Dataset")
    analysis_record = None
    if payload.analysis_id:
        analysis_record = ensure_ownership(analyses_repo.get(payload.analysis_id), user.uid, "Analysis")

    version = payload.version if (payload.version == "cleaned" and ds.get("cleaned_storage_path")) else ds.get("active_version", "original")
    df = load_dataset_dataframe(ds, version=version)

    report_id = f"rep_{uuid.uuid4().hex[:12]}"
    title = payload.title or f"{ds['name']} - Analytical Report"
    path = create_report_file(
        user_id=user.uid,
        report_id=report_id,
        fmt=payload.format,
        title=title,
        dataset_record=ds,
        df=df,
        analysis_record=analysis_record,
    )

    doc = {
        "report_id": report_id,
        "user_id": user.uid,
        "dataset_id": payload.dataset_id,
        "analysis_id": payload.analysis_id,
        "title": title,
        "format": payload.format,
        "storage_path": str(path),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    reports_repo.create(report_id, doc)
    return doc


@router.get("")
async def list_reports(user: AuthenticatedUser = Depends(get_current_user)):
    items = reports_repo.list_by_field("user_id", user.uid)
    return {"reports": items}


@router.get("/{report_id}/download")
async def download_report(report_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    rep = ensure_ownership(reports_repo.get(report_id), user.uid, "Report")
    path = Path(rep["storage_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report file not found.")
    return FileResponse(path=path, filename=f"{rep['title'].replace(' ', '_')}.{rep['format']}")
