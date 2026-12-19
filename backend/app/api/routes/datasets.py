import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.logging import logger
from app.core.security import AuthenticatedUser, ensure_ownership, get_current_user
from app.repositories.store import cleaning_history_repo, datasets_repo
from app.schemas.models import (
    CleanDatasetRequest,
    CleaningHistoryEntry,
    CleaningPreviewResponse,
    ColumnRoleUpdateRequest,
    DatasetMetadata,
    DatasetPreviewResponse,
    DatasetProfile,
    DatasetRenameRequest,
    WorksheetSelectRequest,
)
from app.services.cleaning_service import apply_cleaning_operations
from app.services.profiling_service import extract_schema_columns, generate_dataset_profile
from app.services.rag_service import delete_dataset_vectors, ingest_dataset_context
from app.services.report_service import export_dataframe_csv, export_dataframe_xlsx
from app.services.storage_service import (
    backup_uploaded_file_async,
    delete_dataset_files,
    load_dataset_dataframe,
    read_dataframe_from_bytes,
    save_cleaned_dataframe,
    save_uploaded_file,
)

router = APIRouter(prefix="/datasets", tags=["Datasets"])

ALLOWED_EXTENSIONS = {"csv", "xlsx", "xls"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.post("/upload", response_model=DatasetMetadata, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
    description: str = Form(default=""),
    worksheet_name: Optional[str] = Form(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
):
    logger.info("[UPLOAD] Request received")
    settings = get_settings()
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required.")

    ext = Path(file.filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '.{ext}'. Allowed formats: .csv, .xlsx, .xls.",
        )

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.",
        )
    logger.info("[UPLOAD] File validation completed")

    dataset_id = f"ds_{uuid.uuid4().hex[:12]}"
    storage_path, _ = save_uploaded_file(user.uid, dataset_id, file.filename, content, sync_cloud=False)
    if settings.cloudinary_configured:
        background_tasks.add_task(backup_uploaded_file_async, user.uid, dataset_id, file.filename, storage_path)
    logger.info("[UPLOAD] File storage completed")

    logger.info("[UPLOAD] Dataset parsing started")
    try:
        df, selected_sheet, available_sheets = read_dataframe_from_bytes(content, ext, worksheet_name)
    except Exception as exc:
        logger.error("[UPLOAD] Dataset parsing failed for %s: %s", dataset_id, exc)
        raise HTTPException(status_code=400, detail=f"Failed to parse {ext.upper()} file: {exc}")

    if df.empty and len(df.columns) == 0:
        raise HTTPException(status_code=400, detail="The uploaded dataset contains no columns or rows.")
    logger.info("[UPLOAD] Dataset parsing completed")

    logger.info("[UPLOAD] Profiling started")
    schema_cols = [c.model_dump() for c in extract_schema_columns(df)]
    profile = generate_dataset_profile(dataset_id, df)
    logger.info("[UPLOAD] Profiling completed")
    now = _now()

    record = {
        "dataset_id": dataset_id,
        "owner_id": user.uid,
        "name": (name or Path(file.filename).stem).strip(),
        "description": description.strip(),
        "original_filename": file.filename,
        "file_format": ext,
        "storage_path": storage_path,
        "cleaned_storage_path": None,
        "active_version": "original",
        "file_size_bytes": len(content),
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "worksheet_name": selected_sheet,
        "available_worksheets": available_sheets,
        "schema_columns": schema_cols,
        "profile_summary": profile.model_dump(),
        "processing_status": "profiled",
        "rag_status": "not_indexed",
        "created_at": now,
        "updated_at": now,
    }

    logger.info("[UPLOAD] RAG context generation started")
    try:
        ingest_dataset_context(user.uid, record, profile, df)
        record["rag_status"] = "indexed"
        record["processing_status"] = "indexed"
        logger.info("[UPLOAD] RAG context generation completed")
    except Exception as exc:
        logger.warning("[UPLOAD] RAG context generation failed for %s: %s", dataset_id, exc)
        record["rag_status"] = "error"

    datasets_repo.create(dataset_id, record)
    logger.info("[UPLOAD] Firestore metadata saved")
    logger.info("[UPLOAD] Processing completed")
    return DatasetMetadata(**record)


@router.get("")
async def list_datasets(user: AuthenticatedUser = Depends(get_current_user)):
    items = datasets_repo.list_by_field("owner_id", user.uid)
    return {"datasets": items}


@router.get("/{dataset_id}", response_model=DatasetMetadata)
async def get_dataset(dataset_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    return DatasetMetadata(**record)


@router.patch("/{dataset_id}", response_model=DatasetMetadata)
async def rename_dataset(
    dataset_id: str,
    payload: DatasetRenameRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    updates = {"name": payload.name.strip(), "updated_at": _now()}
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    updated = datasets_repo.update(dataset_id, updates)
    return DatasetMetadata(**updated)


@router.patch("/{dataset_id}/schema", response_model=DatasetMetadata)
async def update_column_roles(
    dataset_id: str,
    payload: ColumnRoleUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    schema_cols = record.get("schema_columns", [])
    for col in schema_cols:
        if col["name"] in payload.roles:
            col["domain_role"] = payload.roles[col["name"]]
    updated = datasets_repo.update(dataset_id, {"schema_columns": schema_cols, "updated_at": _now()})
    return DatasetMetadata(**updated)


@router.post("/{dataset_id}/worksheet", response_model=DatasetMetadata)
async def select_worksheet(
    dataset_id: str,
    payload: WorksheetSelectRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    if record["file_format"] == "csv":
        raise HTTPException(status_code=400, detail="CSV files do not have multiple worksheets.")
    if payload.worksheet_name not in record.get("available_worksheets", []):
        raise HTTPException(status_code=404, detail=f"Worksheet '{payload.worksheet_name}' not found.")

    record["worksheet_name"] = payload.worksheet_name
    df = load_dataset_dataframe(record, version="original")
    profile = generate_dataset_profile(dataset_id, df)
    schema_cols = [c.model_dump() for c in extract_schema_columns(df)]

    updates = {
        "worksheet_name": payload.worksheet_name,
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "schema_columns": schema_cols,
        "profile_summary": profile.model_dump(),
        "cleaned_storage_path": None,
        "active_version": "original",
        "updated_at": _now(),
    }
    record.update(updates)
    try:
        ingest_dataset_context(user.uid, record, profile, df)
        updates["rag_status"] = "indexed"
        updates["processing_status"] = "indexed"
    except Exception:
        updates["rag_status"] = "error"

    updated = datasets_repo.update(dataset_id, updates)
    return DatasetMetadata(**updated)


@router.get("/{dataset_id}/preview", response_model=DatasetPreviewResponse)
async def preview_dataset(
    dataset_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    version: str = Query(default="original"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    df = load_dataset_dataframe(record, version=version)
    total_rows = int(len(df))
    total_pages = max(1, math.ceil(total_rows / page_size))
    start = (page - 1) * page_size
    end = start + page_size

    page_df = df.iloc[start:end].copy()
    # Replace NaN/Inf safely for JSON serialization
    page_df = page_df.where(page_df.notna(), None)
    rows = []
    for r in page_df.to_dict(orient="records"):
        clean_row = {}
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                clean_row[str(k)] = v.isoformat()
            elif isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                clean_row[str(k)] = None
            else:
                clean_row[str(k)] = v
        rows.append(clean_row)

    return DatasetPreviewResponse(
        dataset_id=dataset_id,
        version=version if (version == "cleaned" and record.get("cleaned_storage_path")) else "original",
        columns=[str(c) for c in df.columns],
        rows=rows,
        total_rows=total_rows,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/{dataset_id}/profile", response_model=DatasetProfile)
async def profile_dataset(
    dataset_id: str,
    version: str = Query(default="original"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    df = load_dataset_dataframe(record, version=version)
    profile = generate_dataset_profile(dataset_id, df)
    datasets_repo.update(dataset_id, {"profile_summary": profile.model_dump(), "updated_at": _now()})
    return profile


@router.get("/{dataset_id}/statistics", response_model=DatasetProfile)
async def get_dataset_statistics(
    dataset_id: str,
    version: str = Query(default="original"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    if version == "original" and record.get("profile_summary"):
        return DatasetProfile(**record["profile_summary"])
    df = load_dataset_dataframe(record, version=version)
    return generate_dataset_profile(dataset_id, df)


@router.post("/{dataset_id}/clean", response_model=CleaningPreviewResponse)
async def clean_dataset(
    dataset_id: str,
    payload: CleanDatasetRequest,
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    source_version = "cleaned" if record.get("cleaned_storage_path") else "original"
    df = load_dataset_dataframe(record, version=source_version)
    rows_before, cols_before = int(len(df)), int(len(df.columns))

    try:
        cleaned_df, summaries = apply_cleaning_operations(df, payload.operations)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    rows_after, cols_after = int(len(cleaned_df)), int(len(cleaned_df.columns))

    preview_df = cleaned_df.head(50).where(cleaned_df.head(50).notna(), None)
    preview_rows = preview_df.to_dict(orient="records")

    version_saved = None
    if not payload.preview_only and payload.save_as_cleaned:
        cleaned_path = save_cleaned_dataframe(user.uid, dataset_id, cleaned_df)
        profile = generate_dataset_profile(dataset_id, cleaned_df)
        schema_cols = [c.model_dump() for c in extract_schema_columns(cleaned_df)]

        datasets_repo.update(
            dataset_id,
            {
                "cleaned_storage_path": cleaned_path,
                "active_version": "cleaned",
                "row_count": rows_after,
                "column_count": cols_after,
                "schema_columns": schema_cols,
                "profile_summary": profile.model_dump(),
                "updated_at": _now(),
            },
        )
        history_id = f"cln_{uuid.uuid4().hex[:12]}"
        cleaning_history_repo.create(
            history_id,
            {
                "history_id": history_id,
                "dataset_id": dataset_id,
                "user_id": user.uid,
                "operations": [op.model_dump() for op in payload.operations],
                "summary": summaries,
                "rows_before": rows_before,
                "rows_after": rows_after,
                "columns_before": cols_before,
                "columns_after": cols_after,
                "created_at": _now(),
            },
        )
        version_saved = "cleaned"
        try:
            record["cleaned_storage_path"] = cleaned_path
            ingest_dataset_context(user.uid, record, profile, cleaned_df)
        except Exception as exc:
            logger.warning("RAG re-index after cleaning failed: %s", exc)

    return CleaningPreviewResponse(
        dataset_id=dataset_id,
        preview_only=payload.preview_only,
        rows_before=rows_before,
        rows_after=rows_after,
        columns_before=cols_before,
        columns_after=cols_after,
        operations_applied=summaries,
        preview_columns=[str(c) for c in cleaned_df.columns],
        preview_rows=preview_rows,
        version_saved=version_saved,
    )


@router.get("/{dataset_id}/cleaning-history")
async def get_cleaning_history(dataset_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    items = cleaning_history_repo.list_by_filters({"dataset_id": dataset_id, "user_id": user.uid})
    return {"history": [CleaningHistoryEntry(**i) for i in items]}


@router.get("/{dataset_id}/download")
async def download_dataset(
    dataset_id: str,
    version: str = Query(default="original"),
    fmt: str = Query(default="csv"),
    user: AuthenticatedUser = Depends(get_current_user),
):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    if version == "original" and fmt == record["file_format"]:
        path = Path(record["storage_path"])
        if not path.exists():
            raise HTTPException(status_code=404, detail="Original file not found.")
        return FileResponse(path=path, filename=record["original_filename"])

    df = load_dataset_dataframe(record, version=version)
    settings = get_settings()
    out_dir = Path(settings.STORAGE_DIR) / "reports" / user.uid
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = Path(record["original_filename"]).stem
    if fmt == "xlsx":
        target = out_dir / f"{safe_stem}_{version}.xlsx"
        export_dataframe_xlsx(df, target)
        return FileResponse(path=target, filename=target.name)

    target = out_dir / f"{safe_stem}_{version}.csv"
    export_dataframe_csv(df, target)
    return FileResponse(path=target, filename=target.name)


@router.delete("/{dataset_id}")
async def delete_dataset(dataset_id: str, user: AuthenticatedUser = Depends(get_current_user)):
    record = ensure_ownership(datasets_repo.get(dataset_id), user.uid, "Dataset")
    delete_dataset_files(record)
    try:
        delete_dataset_vectors(user.uid, dataset_id)
    except Exception as exc:
        logger.warning("Failed to delete RAG index for %s: %s", dataset_id, exc)

    for entry in cleaning_history_repo.list_by_filters({"dataset_id": dataset_id, "user_id": user.uid}):
        cleaning_history_repo.delete(entry["history_id"])

    datasets_repo.delete(dataset_id)
    return {"deleted": True, "dataset_id": dataset_id}
