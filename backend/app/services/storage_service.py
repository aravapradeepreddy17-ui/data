import io
from pathlib import Path
from typing import List, Optional, Tuple
import pandas as pd

from app.core.config import get_settings
from app.core.logging import logger
from app.core.security import sanitize_filename


def _upload_to_cloudinary(local_path: Path, folder: str, public_id: str) -> Optional[str]:
    settings = get_settings()
    if not settings.cloudinary_configured:
        return None
    try:
        import cloudinary
        import cloudinary.uploader

        cloudinary.config(
            cloud_name=settings.CLOUDINARY_CLOUD_NAME,
            api_key=settings.CLOUDINARY_API_KEY,
            api_secret=settings.CLOUDINARY_API_SECRET,
            secure=True,
        )
        res = cloudinary.uploader.upload(
            str(local_path),
            folder=folder,
            public_id=public_id,
            resource_type="raw",
            overwrite=True,
            timeout=5,
        )
        return res.get("secure_url")
    except Exception as exc:
        logger.warning("Cloudinary upload skipped/failed: %s", exc)
        return None


def backup_uploaded_file_async(user_id: str, dataset_id: str, filename: str, local_path: str) -> None:
    safe_name = sanitize_filename(filename)
    _upload_to_cloudinary(Path(local_path), f"datalens/{user_id}/uploads", f"{dataset_id}_{safe_name}")


def save_uploaded_file(
    user_id: str,
    dataset_id: str,
    filename: str,
    content: bytes,
    sync_cloud: bool = False,
) -> Tuple[str, Optional[str]]:
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    user_dir = Path(settings.STORAGE_DIR) / "uploads" / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    target = user_dir / f"{dataset_id}_{safe_name}"
    target.write_bytes(content)

    cloud_url = (
        _upload_to_cloudinary(target, f"datalens/{user_id}/uploads", f"{dataset_id}_{safe_name}")
        if sync_cloud
        else None
    )
    return str(target), cloud_url


def save_cleaned_dataframe(user_id: str, dataset_id: str, df: pd.DataFrame) -> str:
    settings = get_settings()
    user_dir = Path(settings.STORAGE_DIR) / "cleaned" / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    target = user_dir / f"{dataset_id}_cleaned.parquet"
    df.to_parquet(target, index=False)
    return str(target)


def list_excel_worksheets(file_bytes: bytes, file_format: str) -> List[str]:
    if file_format == "csv":
        return []
    bio = io.BytesIO(file_bytes)
    engine = "openpyxl" if file_format == "xlsx" else "xlrd"
    excel = pd.ExcelFile(bio, engine=engine)
    return [str(s) for s in excel.sheet_names]


def read_dataframe_from_bytes(
    file_bytes: bytes,
    file_format: str,
    worksheet_name: Optional[str] = None,
) -> Tuple[pd.DataFrame, Optional[str], List[str]]:
    if file_format == "csv":
        last_err = None
        for enc in ("utf-8", "utf-8-sig", "latin-1", "cp1252"):
            try:
                df = pd.read_csv(io.BytesIO(file_bytes), encoding=enc)
                return df, None, []
            except UnicodeDecodeError as exc:
                last_err = exc
                continue
        raise ValueError(f"Unable to decode CSV file: {last_err}")

    engine = "openpyxl" if file_format == "xlsx" else "xlrd"
    excel = pd.ExcelFile(io.BytesIO(file_bytes), engine=engine)
    sheets = [str(s) for s in excel.sheet_names]
    if not sheets:
        raise ValueError("Excel workbook contains no worksheets.")
    selected = worksheet_name if worksheet_name and worksheet_name in sheets else sheets[0]
    if worksheet_name and worksheet_name not in sheets:
        raise ValueError(f"Worksheet '{worksheet_name}' not found. Available: {', '.join(sheets)}")
    df = pd.read_excel(excel, sheet_name=selected)
    return df, selected, sheets


def load_dataset_dataframe(dataset_record: dict, version: str = "original") -> pd.DataFrame:
    if version == "cleaned" and dataset_record.get("cleaned_storage_path"):
        cleaned_path = Path(dataset_record["cleaned_storage_path"])
        if cleaned_path.exists():
            return pd.read_parquet(cleaned_path)

    storage_path = Path(dataset_record["storage_path"])
    if not storage_path.exists():
        raise FileNotFoundError("Dataset file is missing from storage.")

    file_bytes = storage_path.read_bytes()
    df, _, _ = read_dataframe_from_bytes(
        file_bytes=file_bytes,
        file_format=dataset_record["file_format"],
        worksheet_name=dataset_record.get("worksheet_name"),
    )
    return df


def delete_dataset_files(dataset_record: dict) -> None:
    for key in ("storage_path", "cleaned_storage_path"):
        p = dataset_record.get(key)
        if p:
            try:
                path = Path(p)
                if path.exists():
                    path.unlink()
            except Exception as exc:
                logger.warning("Failed to delete file %s: %s", p, exc)
