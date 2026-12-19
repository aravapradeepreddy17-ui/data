import math
import warnings
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from app.schemas.models import ColumnProfile, ColumnSchema, DatasetProfile, QualityIssue


def _safe_float(val: Any) -> Optional[float]:
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return None
    try:
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
    except Exception:
        return None


def _safe_scalar(val: Any) -> Any:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        return _safe_float(val)
    if isinstance(val, (pd.Timestamp,)):
        return val.isoformat()
    return str(val) if not isinstance(val, (int, float, str, bool)) else val


def detect_semantic_type(series: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"

    non_null = series.dropna()
    if non_null.empty:
        return "categorical"

    # Sample up to 200 values to check if object column is actually dates
    sample = non_null.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    if parsed.notna().mean() >= 0.8:
        return "datetime"

    unique_ratio = non_null.nunique() / max(len(non_null), 1)
    avg_len = sample.str.len().mean()
    if unique_ratio > 0.7 and avg_len > 30:
        return "text"
    return "categorical"


def detect_domain_role(col_name: str, semantic_type: str) -> str:
    n = col_name.lower().replace("-", "_").replace(" ", "_")
    if semantic_type == "datetime" or any(k in n for k in ("date", "time", "timestamp", "created_at", "order_dt")):
        return "date"
    if any(k in n for k in ("inflow", "received", "stock_in", "restock", "inbound")):
        return "inventory_inflow"
    if any(k in n for k in ("outflow", "dispatched", "stock_out", "issued", "outbound")):
        return "inventory_outflow"
    if any(k in n for k in ("transaction_type", "txn_type", "order_type", "movement_type", "type")):
        if semantic_type == "categorical":
            return "transaction_type"
    if semantic_type == "numerical" and any(
        k in n for k in ("revenue", "sales_amount", "amount", "price", "cost", "profit", "total_sales", "purchase_amount", "salary", "income", "spend")
    ):
        return "monetary"
    if semantic_type == "numerical" and any(
        k in n for k in ("qty", "quantity", "units", "count", "sold", "volume", "stock", "inventory")
    ):
        return "quantity"
    if semantic_type in ("categorical", "text") and any(
        k in n for k in ("book", "product", "item", "category", "sku", "department", "region", "brand", "title", "name")
    ):
        return "product_or_category"
    if n.endswith("_id") or n == "id":
        return "identifier"
    return "general"


def extract_schema_columns(df: pd.DataFrame) -> List[ColumnSchema]:
    schemas: List[ColumnSchema] = []
    for col in df.columns:
        sem = detect_semantic_type(df[col])
        schemas.append(
            ColumnSchema(
                name=str(col),
                dtype=str(df[col].dtype),
                semantic_type=sem,
                domain_role=detect_domain_role(str(col), sem),
            )
        )
    return schemas


def generate_dataset_profile(dataset_id: str, df: pd.DataFrame) -> DatasetProfile:
    row_count = int(len(df))
    col_count = int(len(df.columns))
    duplicate_row_count = int(df.duplicated().sum()) if row_count > 0 else 0
    empty_row_count = int(df.isna().all(axis=1).sum()) if row_count > 0 and col_count > 0 else 0
    empty_column_names = [str(c) for c in df.columns if df[c].isna().all()]

    total_cells = row_count * col_count
    total_missing_cells = int(df.isna().sum().sum()) if total_cells > 0 else 0
    missing_cell_pct = round((total_missing_cells / total_cells) * 100, 2) if total_cells > 0 else 0.0

    columns_profile: List[ColumnProfile] = []
    issues: List[QualityIssue] = []

    if empty_row_count > 0:
        issues.append(
            QualityIssue(
                severity="warning",
                category="empty_rows",
                description=f"{empty_row_count} completely empty row(s) detected.",
                affected_count=empty_row_count,
                suggested_action="drop_missing_rows",
            )
        )

    if empty_column_names:
        issues.append(
            QualityIssue(
                severity="critical",
                category="empty_columns",
                description=f"Columns with 100% missing values: {', '.join(empty_column_names)}.",
                affected_count=len(empty_column_names),
                suggested_action="drop_missing_columns",
            )
        )

    if duplicate_row_count > 0:
        issues.append(
            QualityIssue(
                severity="warning",
                category="duplicates",
                description=f"{duplicate_row_count} duplicate row(s) detected.",
                affected_count=duplicate_row_count,
                suggested_action="remove_duplicates",
            )
        )

    num_cols: List[str] = []

    for col in df.columns:
        col_name = str(col)
        s = df[col]
        sem_type = detect_semantic_type(s)
        non_null_count = int(s.notna().sum())
        missing_count = int(s.isna().sum())
        missing_pct = round((missing_count / row_count) * 100, 2) if row_count > 0 else 0.0
        unique_count = int(s.nunique(dropna=True))

        col_min = col_max = col_mean = col_median = col_std = None
        outlier_count = 0

        if sem_type == "numerical" and non_null_count > 0:
            num_cols.append(col_name)
            num_s = pd.to_numeric(s, errors="coerce").dropna()
            if not num_s.empty:
                col_min = _safe_float(num_s.min())
                col_max = _safe_float(num_s.max())
                col_mean = _safe_float(num_s.mean())
                col_median = _safe_float(num_s.median())
                col_std = _safe_float(num_s.std()) if len(num_s) > 1 else 0.0

                q1 = num_s.quantile(0.25)
                q3 = num_s.quantile(0.75)
                iqr = q3 - q1
                if iqr > 0:
                    lower = q1 - 1.5 * iqr
                    upper = q3 + 1.5 * iqr
                    outlier_count = int(((num_s < lower) | (num_s > upper)).sum())
                    if outlier_count > 0:
                        issues.append(
                            QualityIssue(
                                severity="info",
                                category="outliers",
                                column=col_name,
                                description=f"Column '{col_name}' has {outlier_count} potential IQR outlier(s).",
                                affected_count=outlier_count,
                            )
                        )
        elif sem_type == "datetime" and non_null_count > 0:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                dt_s = pd.to_datetime(s, errors="coerce").dropna()
            if not dt_s.empty:
                col_min = _safe_scalar(dt_s.min())
                col_max = _safe_scalar(dt_s.max())
            if not pd.api.types.is_datetime64_any_dtype(s):
                issues.append(
                    QualityIssue(
                        severity="info",
                        category="unparsed_dates",
                        column=col_name,
                        description=f"Column '{col_name}' appears to contain dates stored as text.",
                        affected_count=non_null_count,
                        suggested_action="parse_dates",
                    )
                )

        if missing_count > 0 and col_name not in empty_column_names:
            sev = "critical" if missing_pct >= 30 else "warning"
            issues.append(
                QualityIssue(
                    severity=sev,
                    category="missing_values",
                    column=col_name,
                    description=f"Column '{col_name}' has {missing_count} missing value(s) ({missing_pct}%).",
                    affected_count=missing_count,
                    suggested_action="impute_median" if sem_type == "numerical" else "impute_mode",
                )
            )

        if sem_type == "categorical" and non_null_count > 0:
            str_vals = s.dropna().astype(str)
            stripped_lower = str_vals.str.strip().str.lower()
            if stripped_lower.nunique() < str_vals.nunique():
                issues.append(
                    QualityIssue(
                        severity="warning",
                        category="inconsistent_categories",
                        column=col_name,
                        description=f"Column '{col_name}' has inconsistent casing or extra whitespace across categories.",
                        affected_count=int(str_vals.nunique() - stripped_lower.nunique()),
                        suggested_action="standardize_categorical",
                    )
                )

        vc = s.dropna().value_counts().head(5)
        top_values = [{"value": _safe_scalar(idx), "count": int(cnt)} for idx, cnt in vc.items()]

        columns_profile.append(
            ColumnProfile(
                name=col_name,
                dtype=str(s.dtype),
                semantic_type=sem_type,
                non_null_count=non_null_count,
                missing_count=missing_count,
                missing_percentage=missing_pct,
                unique_count=unique_count,
                min=col_min,
                max=col_max,
                mean=col_mean,
                median=col_median,
                std=col_std,
                top_values=top_values,
                outlier_count=outlier_count,
            )
        )

    correlation_matrix: Optional[Dict[str, Dict[str, float]]] = None
    if len(num_cols) >= 2:
        corr_df = df[num_cols].apply(pd.to_numeric, errors="coerce").corr()
        correlation_matrix = {}
        for r_col in corr_df.columns:
            correlation_matrix[str(r_col)] = {
                str(c_col): round(float(corr_df.loc[r_col, c_col]), 4)
                if not pd.isna(corr_df.loc[r_col, c_col])
                else 0.0
                for c_col in corr_df.columns
            }

    dup_penalty = (duplicate_row_count / max(row_count, 1)) * 20
    missing_penalty = missing_cell_pct * 0.6
    empty_col_penalty = (len(empty_column_names) / max(col_count, 1)) * 20
    quality_score = round(max(0.0, min(100.0, 100.0 - dup_penalty - missing_penalty - empty_col_penalty)), 1)

    return DatasetProfile(
        dataset_id=dataset_id,
        row_count=row_count,
        column_count=col_count,
        duplicate_row_count=duplicate_row_count,
        empty_row_count=empty_row_count,
        empty_column_names=empty_column_names,
        total_missing_cells=total_missing_cells,
        missing_cell_percentage=missing_cell_pct,
        quality_score=quality_score,
        columns=columns_profile,
        issues=issues,
        correlation_matrix=correlation_matrix,
    )
