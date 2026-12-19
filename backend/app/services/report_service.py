import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.config import get_settings
from app.core.security import sanitize_export_value


def sanitize_dataframe_for_export(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if out[col].dtype == object or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(sanitize_export_value)
    return out


def export_dataframe_csv(df: pd.DataFrame, target_path: Path) -> Path:
    safe_df = sanitize_dataframe_for_export(df)
    safe_df.to_csv(target_path, index=False, encoding="utf-8-sig")
    return target_path


def export_dataframe_xlsx(df: pd.DataFrame, target_path: Path) -> Path:
    safe_df = sanitize_dataframe_for_export(df)
    safe_df.to_excel(target_path, index=False, engine="openpyxl")
    return target_path


def generate_pdf_report(
    target_path: Path,
    title: str,
    dataset_record: dict,
    analysis_record: Optional[dict] = None,
    profile_summary: Optional[dict] = None,
    sample_df: Optional[pd.DataFrame] = None,
) -> Path:
    doc = SimpleDocTemplate(str(target_path), pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    story: List[Any] = []

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    story.append(Paragraph(title, styles["Title"]))
    story.append(Paragraph(f"Generated: {now_str}", styles["Normal"]))
    story.append(Spacer(1, 14))

    story.append(Paragraph("Dataset Information", styles["Heading2"]))
    ds_info = [
        ["Dataset Name", str(dataset_record.get("name", ""))],
        ["Original Filename", str(dataset_record.get("original_filename", ""))],
        ["Format", str(dataset_record.get("file_format", "")).upper()],
        ["Rows x Columns", f"{dataset_record.get('row_count', 0)} x {dataset_record.get('column_count', 0)}"],
        ["Worksheet", str(dataset_record.get("worksheet_name") or "N/A")],
    ]
    t_info = Table(ds_info, colWidths=[150, 360])
    t_info.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(t_info)
    story.append(Spacer(1, 14))

    if analysis_record:
        story.append(Paragraph("Analysis Question", styles["Heading2"]))
        story.append(Paragraph(str(analysis_record.get("question", "")), styles["Normal"]))
        story.append(Spacer(1, 10))

        story.append(Paragraph("Direct Answer", styles["Heading2"]))
        story.append(Paragraph(str(analysis_record.get("direct_answer", "")), styles["Normal"]))
        story.append(Spacer(1, 10))

        if analysis_record.get("methodology"):
            story.append(Paragraph("Methodology", styles["Heading2"]))
            story.append(Paragraph(str(analysis_record.get("methodology")), styles["Normal"]))
            story.append(Spacer(1, 10))

        findings = analysis_record.get("key_findings") or []
        if findings:
            story.append(Paragraph("Key Findings", styles["Heading2"]))
            for f in findings:
                story.append(Paragraph(f"• {f}", styles["Normal"]))
            story.append(Spacer(1, 10))

        metrics = analysis_record.get("summary_metrics") or {}
        if metrics:
            story.append(Paragraph("Statistical Results", styles["Heading2"]))
            m_rows = [["Metric", "Value"]] + [[str(k), str(v)] for k, v in metrics.items()]
            t_m = Table(m_rows, colWidths=[220, 290])
            t_m.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            story.append(t_m)
            story.append(Spacer(1, 12))

        data_rows = analysis_record.get("data") or []
        if data_rows:
            story.append(Paragraph("Computed Data Table (Top Rows)", styles["Heading2"]))
            cols = list(data_rows[0].keys())[:6]
            table_data = [cols] + [[str(r.get(c, ""))[:28] for c in cols] for r in data_rows[:20]]
            col_w = max(70, int(510 / max(len(cols), 1)))
            t_data = Table(table_data, colWidths=[col_w] * len(cols))
            t_data.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(t_data)

    elif sample_df is not None and not sample_df.empty:
        story.append(Paragraph("Dataset Preview (Top 20 Rows)", styles["Heading2"]))
        cols = [str(c) for c in sample_df.columns[:6]]
        table_data = [cols] + [[str(row[c])[:28] for c in cols] for _, row in sample_df.head(20).iterrows()]
        col_w = max(70, int(510 / max(len(cols), 1)))
        t_data = Table(table_data, colWidths=[col_w] * len(cols))
        t_data.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(t_data)

    doc.build(story)
    return target_path


def create_report_file(
    user_id: str,
    report_id: str,
    fmt: str,
    title: str,
    dataset_record: dict,
    df: pd.DataFrame,
    analysis_record: Optional[dict] = None,
) -> Path:
    settings = get_settings()
    user_dir = Path(settings.STORAGE_DIR) / "reports" / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    target = user_dir / f"{report_id}.{fmt}"

    export_df = df
    if analysis_record and analysis_record.get("data"):
        export_df = pd.DataFrame(analysis_record["data"])

    if fmt == "csv":
        return export_dataframe_csv(export_df, target)
    if fmt == "xlsx":
        return export_dataframe_xlsx(export_df, target)
    return generate_pdf_report(
        target_path=target,
        title=title,
        dataset_record=dataset_record,
        analysis_record=analysis_record,
        sample_df=df,
    )
