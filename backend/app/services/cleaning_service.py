import warnings
from typing import Any, Dict, List, Tuple
import numpy as np
import pandas as pd

from app.schemas.models import CleaningOperation


def _validate_columns(df: pd.DataFrame, columns: List[str]) -> List[str]:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"Column(s) not found in dataset: {', '.join(missing)}")
    return columns


def apply_cleaning_operations(
    df: pd.DataFrame,
    operations: List[CleaningOperation],
) -> Tuple[pd.DataFrame, List[str]]:
    work = df.copy()
    summaries: List[str] = []

    for op in operations:
        name = op.operation
        cols = op.columns or []
        params = op.params or {}

        if name == "impute_mean":
            targets = _validate_columns(work, cols) if cols else list(work.select_dtypes(include="number").columns)
            for c in targets:
                num_s = pd.to_numeric(work[c], errors="coerce")
                mean_val = num_s.mean()
                if pd.isna(mean_val):
                    raise ValueError(f"Cannot compute mean for column '{c}' (no numeric values).")
                work[c] = num_s.fillna(round(float(mean_val), 4))
            summaries.append(f"Imputed missing values with mean on: {', '.join(targets)}")

        elif name == "impute_median":
            targets = _validate_columns(work, cols) if cols else list(work.select_dtypes(include="number").columns)
            for c in targets:
                num_s = pd.to_numeric(work[c], errors="coerce")
                med_val = num_s.median()
                if pd.isna(med_val):
                    raise ValueError(f"Cannot compute median for column '{c}' (no numeric values).")
                work[c] = num_s.fillna(float(med_val))
            summaries.append(f"Imputed missing values with median on: {', '.join(targets)}")

        elif name == "impute_mode":
            targets = _validate_columns(work, cols) if cols else list(work.columns)
            for c in targets:
                modes = work[c].mode(dropna=True)
                if not modes.empty:
                    work[c] = work[c].fillna(modes.iloc[0])
            summaries.append(f"Imputed missing values with mode on: {', '.join(targets)}")

        elif name == "ffill":
            targets = _validate_columns(work, cols) if cols else list(work.columns)
            work[targets] = work[targets].ffill()
            summaries.append(f"Forward-filled missing values on: {', '.join(targets)}")

        elif name == "bfill":
            targets = _validate_columns(work, cols) if cols else list(work.columns)
            work[targets] = work[targets].bfill()
            summaries.append(f"Backward-filled missing values on: {', '.join(targets)}")

        elif name == "interpolate":
            targets = _validate_columns(work, cols) if cols else list(work.select_dtypes(include="number").columns)
            for c in targets:
                work[c] = pd.to_numeric(work[c], errors="coerce").interpolate(method="linear")
            summaries.append(f"Linearly interpolated missing values on: {', '.join(targets)}")

        elif name == "drop_missing_rows":
            before = len(work)
            if cols:
                _validate_columns(work, cols)
                work = work.dropna(subset=cols)
            else:
                how = params.get("how", "any")
                work = work.dropna(how=how)
            removed = before - len(work)
            summaries.append(f"Dropped {removed} row(s) with missing values")

        elif name == "drop_missing_columns":
            threshold = float(params.get("min_missing_ratio", 1.0))
            if cols:
                _validate_columns(work, cols)
                work = work.drop(columns=cols)
                summaries.append(f"Dropped column(s): {', '.join(cols)}")
            else:
                to_drop = [c for c in work.columns if work[c].isna().mean() >= threshold]
                work = work.drop(columns=to_drop)
                summaries.append(f"Dropped {len(to_drop)} column(s) with >= {int(threshold * 100)}% missing")

        elif name == "remove_duplicates":
            before = len(work)
            subset = _validate_columns(work, cols) if cols else None
            keep = params.get("keep", "first")
            work = work.drop_duplicates(subset=subset, keep=keep)
            summaries.append(f"Removed {before - len(work)} duplicate row(s)")

        elif name == "convert_dtype":
            target_dtype = params.get("dtype", "string")
            targets = _validate_columns(work, cols)
            for c in targets:
                if target_dtype in ("int", "int64"):
                    work[c] = pd.to_numeric(work[c], errors="coerce").astype("Int64")
                elif target_dtype in ("float", "float64"):
                    work[c] = pd.to_numeric(work[c], errors="coerce")
                elif target_dtype in ("string", "str"):
                    work[c] = work[c].astype(str)
                elif target_dtype == "bool":
                    work[c] = work[c].astype(bool)
                elif target_dtype == "datetime":
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        work[c] = pd.to_datetime(work[c], errors="coerce")
                else:
                    raise ValueError(f"Unsupported target dtype '{target_dtype}'.")
            summaries.append(f"Converted {', '.join(targets)} to {target_dtype}")

        elif name == "rename_column":
            mapping = params.get("mapping", {})
            if not mapping and len(cols) == 1 and params.get("new_name"):
                mapping = {cols[0]: params["new_name"]}
            _validate_columns(work, list(mapping.keys()))
            work = work.rename(columns=mapping)
            summaries.append(f"Renamed column(s): {', '.join(f'{k} -> {v}' for k, v in mapping.items())}")

        elif name == "remove_columns":
            targets = _validate_columns(work, cols)
            work = work.drop(columns=targets)
            summaries.append(f"Removed column(s): {', '.join(targets)}")

        elif name == "reorder_columns":
            order = params.get("order") or cols
            _validate_columns(work, order)
            remaining = [c for c in work.columns if c not in order]
            work = work[order + remaining]
            summaries.append("Reordered dataset columns")

        elif name == "standardize_categorical":
            targets = _validate_columns(work, cols)
            case_mode = params.get("case", "title")
            for c in targets:
                mask = work[c].notna()
                s = work.loc[mask, c].astype(str).str.strip()
                if case_mode == "lower":
                    s = s.str.lower()
                elif case_mode == "upper":
                    s = s.str.upper()
                else:
                    s = s.str.title()
                work.loc[mask, c] = s
            summaries.append(f"Standardized categorical formatting on: {', '.join(targets)}")

        elif name == "parse_dates":
            targets = _validate_columns(work, cols)
            for c in targets:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    work[c] = pd.to_datetime(work[c], errors="coerce")
            summaries.append(f"Parsed datetime column(s): {', '.join(targets)}")

        elif name == "filter_rows":
            col = params.get("column") or (cols[0] if cols else None)
            if not col or col not in work.columns:
                raise ValueError("Valid 'column' is required for filter_rows.")
            op_type = params.get("operator", "eq")
            val = params.get("value")
            before = len(work)
            if op_type == "eq":
                work = work[work[col] == val]
            elif op_type == "neq":
                work = work[work[col] != val]
            elif op_type == "gt":
                work = work[pd.to_numeric(work[col], errors="coerce") > float(val)]
            elif op_type == "lt":
                work = work[pd.to_numeric(work[col], errors="coerce") < float(val)]
            elif op_type == "contains":
                work = work[work[col].astype(str).str.contains(str(val), case=False, na=False)]
            elif op_type == "not_null":
                work = work[work[col].notna()]
            summaries.append(f"Filtered '{col}' ({op_type}), kept {len(work)}/{before} rows")

        elif name == "sort_records":
            targets = _validate_columns(work, cols)
            asc = bool(params.get("ascending", True))
            work = work.sort_values(by=targets, ascending=asc)
            summaries.append(f"Sorted by {', '.join(targets)} ({'asc' if asc else 'desc'})")

        elif name in ("minmax_scale", "standardize_scale", "normalize_scale"):
            targets = _validate_columns(work, cols)
            for c in targets:
                num_s = pd.to_numeric(work[c], errors="coerce")
                if name == "minmax_scale":
                    mn, mx = num_s.min(), num_s.max()
                    if mx == mn:
                        work[c] = 0.0
                    else:
                        work[c] = (num_s - mn) / (mx - mn)
                elif name == "standardize_scale":
                    std = num_s.std()
                    mean = num_s.mean()
                    work[c] = 0.0 if (std == 0 or pd.isna(std)) else (num_s - mean) / std
                else:
                    norm = np.linalg.norm(num_s.fillna(0).to_numpy(dtype=float))
                    work[c] = 0.0 if norm == 0 else num_s / norm
            summaries.append(f"Applied {name} to: {', '.join(targets)}")

        else:
            raise ValueError(f"Unsupported cleaning operation: {name}")

    work = work.reset_index(drop=True)
    return work, summaries
