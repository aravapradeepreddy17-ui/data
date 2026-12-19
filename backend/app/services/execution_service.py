import math
import warnings
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.schemas.models import AnalysisPlan, AutoDashboardPlan, FilterSpec, MetricSpec
from app.services.date_service import filter_dataframe_by_date_range, resolve_date_preset
from app.services.visualization_service import build_visualization_for_plan


def _get_reference_date() -> date:
    settings = get_settings()
    if settings.REFERENCE_DATE.strip():
        try:
            return date.fromisoformat(settings.REFERENCE_DATE.strip())
        except ValueError:
            pass
    try:
        tz = ZoneInfo(settings.APP_TIMEZONE)
    except Exception:
        tz = ZoneInfo("UTC")
    return datetime.now(tz).date()


def _find_date_column(df: pd.DataFrame, explicit_col: Optional[str] = None) -> Optional[str]:
    if explicit_col and explicit_col in df.columns:
        return explicit_col
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            return str(c)
    for c in df.columns:
        if "date" in str(c).lower():
            return str(c)
    return None


def _clean_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, float) and (math.isnan(val) or math.isinf(val)):
        return None
    if pd.isna(val):
        return None
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        f = float(val)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    return val


def _df_to_records(df: pd.DataFrame, limit: int = 200) -> Tuple[List[Dict[str, Any]], List[str]]:
    sliced = df.head(limit)
    cols = [str(c) for c in sliced.columns]
    records = []
    for row in sliced.to_dict(orient="records"):
        records.append({str(k): _clean_value(v) for k, v in row.items()})
    return records, cols


def _apply_filters(df: pd.DataFrame, filters: List[FilterSpec]) -> pd.DataFrame:
    work = df.copy()
    for flt in filters:
        if flt.column not in work.columns:
            raise ValueError(f"Filter column '{flt.column}' does not exist in dataset.")
        col = work[flt.column]
        op = flt.operator
        val = flt.value

        if op == "is_null":
            work = work[col.isna()]
        elif op == "not_null":
            work = work[col.notna()]
        elif op == "eq":
            if pd.api.types.is_numeric_dtype(col):
                work = work[pd.to_numeric(col, errors="coerce") == float(val)]
            else:
                work = work[col.astype(str).str.lower() == str(val).lower()]
        elif op == "neq":
            if pd.api.types.is_numeric_dtype(col):
                work = work[pd.to_numeric(col, errors="coerce") != float(val)]
            else:
                work = work[col.astype(str).str.lower() != str(val).lower()]
        elif op in ("gt", "gte", "lt", "lte"):
            num_col = pd.to_numeric(col, errors="coerce")
            target = float(val)
            if op == "gt":
                work = work[num_col > target]
            elif op == "gte":
                work = work[num_col >= target]
            elif op == "lt":
                work = work[num_col < target]
            elif op == "lte":
                work = work[num_col <= target]
        elif op == "contains":
            work = work[col.astype(str).str.contains(str(val), case=False, na=False)]
        elif op == "in":
            vals = val if isinstance(val, list) else [v.strip() for v in str(val).split(",")]
            lower_vals = {str(v).lower() for v in vals}
            work = work[col.astype(str).str.lower().isin(lower_vals)]
    return work


def _validate_plan_columns(df: pd.DataFrame, plan: AnalysisPlan) -> None:
    cols = set(str(c) for c in df.columns)
    for c in plan.columns:
        if c not in cols:
            raise ValueError(f"Column '{c}' not found in dataset. Available columns: {', '.join(sorted(cols))}")
    for c in plan.group_by:
        if c not in cols:
            raise ValueError(f"Group-by column '{c}' not found in dataset.")
    for m in plan.metrics:
        if m.column not in cols:
            raise ValueError(f"Metric column '{m.column}' not found in dataset.")
    if plan.date_column and plan.date_column not in cols:
        raise ValueError(f"Date column '{plan.date_column}' not found in dataset.")
    if plan.date_range and plan.date_range.date_column and plan.date_range.date_column not in cols:
        raise ValueError(f"Date column '{plan.date_range.date_column}' not found in dataset.")
    if plan.compare_date_range and plan.compare_date_range.date_column and plan.compare_date_range.date_column not in cols:
        raise ValueError(f"Date column '{plan.compare_date_range.date_column}' not found in dataset.")


def _compute_agg_series(series: pd.Series, agg: str) -> Any:
    if agg in ("sum", "mean", "avg", "median", "std", "min", "max"):
        if agg in ("sum", "mean", "avg", "median", "std"):
            num_s = pd.to_numeric(series, errors="coerce").dropna()
            if num_s.empty:
                return None
            if agg == "sum":
                return float(num_s.sum())
            if agg in ("mean", "avg"):
                return float(num_s.mean())
            if agg == "median":
                return float(num_s.median())
            if agg == "std":
                return float(num_s.std()) if len(num_s) > 1 else 0.0
        else:
            s_clean = series.dropna()
            if s_clean.empty:
                return None
            return s_clean.min() if agg == "min" else s_clean.max()
    if agg == "count":
        return int(series.notna().sum())
    if agg == "nunique":
        return int(series.nunique(dropna=True))
    raise ValueError(f"Unsupported aggregation '{agg}'.")


def execute_analysis_plan(
    df: pd.DataFrame,
    plan: AnalysisPlan,
) -> Tuple[List[Dict[str, Any]], List[str], Dict[str, Any]]:
    if plan.operation == "unsupported":
        raise ValueError(plan.limitation_reason or "This analytical request is not supported on the current dataset.")

    _validate_plan_columns(df, plan)
    settings = get_settings()
    ref_date = _get_reference_date()
    work = _apply_filters(df, plan.filters) if plan.filters else df.copy()
    limit = plan.limit or 20
    op = plan.operation

    if op == "period_comparison":
        dr_a = plan.date_range
        dr_b = plan.compare_date_range
        if not dr_a or not dr_b or not dr_a.preset or not dr_b.preset or dr_a.preset == "none" or dr_b.preset == "none":
            raise ValueError("Period comparison requires both date_range and compare_date_range presets.")
        date_col = _find_date_column(work, dr_a.date_column or dr_b.date_column or plan.date_column)
        if not date_col:
            raise ValueError("This dataset does not contain a date column for time-based comparison.")

        start_a, end_a, label_a = resolve_date_preset(
            dr_a.preset, settings.APP_TIMEZONE, dr_a.start_date, dr_a.end_date, reference_date=ref_date
        )
        start_b, end_b, label_b = resolve_date_preset(
            dr_b.preset, settings.APP_TIMEZONE, dr_b.start_date, dr_b.end_date, reference_date=ref_date
        )
        df_a = filter_dataframe_by_date_range(work, date_col, start_a, end_a)
        df_b = filter_dataframe_by_date_range(work, date_col, start_b, end_b)

        metrics = plan.metrics
        if not metrics:
            num_cols = [c for c in work.select_dtypes(include="number").columns]
            metrics = [MetricSpec(column=num_cols[0], aggregation="sum")] if num_cols else [MetricSpec(column=date_col, aggregation="count")]

        row_a: Dict[str, Any] = {"period": label_a, "date_range": f"{start_a} to {end_a}", "row_count": int(len(df_a))}
        row_b: Dict[str, Any] = {"period": label_b, "date_range": f"{start_b} to {end_b}", "row_count": int(len(df_b))}
        summary: Dict[str, Any] = {
            "date_column": date_col,
            "period_a": f"{label_a} ({start_a} to {end_a})",
            "period_b": f"{label_b} ({start_b} to {end_b})",
        }
        metric_cols: List[str] = []
        for m in metrics:
            agg_name = "mean" if m.aggregation == "avg" else m.aggregation
            key = f"{m.column}_{m.aggregation}"
            metric_cols.append(key)
            val_a = _clean_value(_compute_agg_series(df_a[m.column], agg_name)) if not df_a.empty else 0.0
            val_b = _clean_value(_compute_agg_series(df_b[m.column], agg_name)) if not df_b.empty else 0.0
            row_a[key] = val_a if val_a is not None else 0.0
            row_b[key] = val_b if val_b is not None else 0.0
            summary[f"{label_a}_{key}"] = row_a[key]
            summary[f"{label_b}_{key}"] = row_b[key]
            if isinstance(row_a[key], (int, float)) and isinstance(row_b[key], (int, float)):
                diff = round(float(row_a[key]) - float(row_b[key]), 4)
                summary[f"diff_{key}"] = diff
                if float(row_b[key]) != 0.0:
                    summary[f"pct_change_{key}"] = round((diff / float(row_b[key])) * 100.0, 2)

        return [row_a, row_b], ["period", "date_range", "row_count"] + metric_cols, summary

    if plan.date_range and plan.date_range.preset and plan.date_range.preset != "none":
        date_col = _find_date_column(work, plan.date_range.date_column or plan.date_column)
        if not date_col:
            raise ValueError("This dataset does not contain a date column for time-based filtering.")
        start_d, end_d, _ = resolve_date_preset(
            plan.date_range.preset,
            settings.APP_TIMEZONE,
            plan.date_range.start_date,
            plan.date_range.end_date,
            reference_date=ref_date,
        )
        work = filter_dataframe_by_date_range(work, date_col, start_d, end_d)

    if work.empty and op not in ("dataset_info", "missing_values", "duplicates"):
        return [], list(work.columns), {"matched_rows": 0, "note": "No rows matched the specified filters."}

    if op == "dataset_info":
        info_rows = [
            {
                "column": str(c),
                "dtype": str(work[c].dtype),
                "non_null": int(work[c].notna().sum()),
                "missing": int(work[c].isna().sum()),
                "unique": int(work[c].nunique(dropna=True)),
            }
            for c in work.columns
        ]
        return info_rows, ["column", "dtype", "non_null", "missing", "unique"], {
            "total_rows": int(len(work)),
            "total_columns": int(len(work.columns)),
        }

    if op == "head":
        sub = work[plan.columns] if plan.columns else work
        records, cols = _df_to_records(sub, limit=limit)
        return records, cols, {"rows_returned": len(records), "total_rows": int(len(work))}

    if op == "tail":
        sub = work[plan.columns] if plan.columns else work
        records, cols = _df_to_records(sub.tail(limit), limit=limit)
        return records, cols, {"rows_returned": len(records), "total_rows": int(len(work))}

    if op == "filter":
        sub = work[plan.columns] if plan.columns else work
        if plan.sort and plan.sort.column in sub.columns:
            sub = sub.sort_values(by=plan.sort.column, ascending=(plan.sort.order == "ascending"))
        records, cols = _df_to_records(sub, limit=limit)
        return records, cols, {"matched_rows": int(len(work)), "rows_returned": len(records)}

    if op == "sort":
        sub = work[plan.columns] if plan.columns else work
        sort_col = plan.sort.column if plan.sort and plan.sort.column in sub.columns else (plan.columns[0] if plan.columns else sub.columns[0])
        asc = (plan.sort.order == "ascending") if plan.sort else False
        sub = sub.sort_values(by=sort_col, ascending=asc)
        records, cols = _df_to_records(sub, limit=limit)
        return records, cols, {"sorted_by": sort_col, "order": "ascending" if asc else "descending"}

    if op == "aggregate":
        metrics = plan.metrics
        if not metrics:
            num_cols = list(work.select_dtypes(include="number").columns)
            if not num_cols:
                raise ValueError("No numeric columns available for aggregation.")
            metrics = [MetricSpec(column=c, aggregation="mean") for c in num_cols[:5]]

        summary: Dict[str, Any] = {}
        rows = []
        for m in metrics:
            val = _compute_agg_series(work[m.column], m.aggregation)
            key = f"{m.column}_{m.aggregation}"
            cleaned = _clean_value(val)
            summary[key] = cleaned
            rows.append({"metric": key, "column": m.column, "aggregation": m.aggregation, "value": cleaned})
        return rows, ["metric", "column", "aggregation", "value"], summary

    if op in ("group_by", "top_n", "bottom_n", "percentage_share"):
        if not plan.group_by:
            raise ValueError(f"Operation '{op}' requires at least one group_by column.")

        metrics = plan.metrics
        if not metrics:
            num_cols = [c for c in work.select_dtypes(include="number").columns if c not in plan.group_by]
            if num_cols:
                metrics = [MetricSpec(column=num_cols[0], aggregation="sum")]
            else:
                metrics = [MetricSpec(column=plan.group_by[0], aggregation="count")]

        grouped = work.groupby(plan.group_by, dropna=False)
        result_df = pd.DataFrame()
        for idx_col_vals, grp in grouped:
            row_dict: Dict[str, Any] = {}
            if len(plan.group_by) == 1:
                val = idx_col_vals[0] if isinstance(idx_col_vals, tuple) else idx_col_vals
                row_dict[plan.group_by[0]] = val
            else:
                for g_col, g_val in zip(plan.group_by, idx_col_vals):
                    row_dict[g_col] = g_val
            for m in metrics:
                agg_name = "mean" if m.aggregation == "avg" else m.aggregation
                out_col = f"{m.column}_{m.aggregation}"
                row_dict[out_col] = _compute_agg_series(grp[m.column], agg_name)
            result_df = pd.concat([result_df, pd.DataFrame([row_dict])], ignore_index=True)

        primary_metric_col = f"{metrics[0].column}_{metrics[0].aggregation}"
        if op == "percentage_share" and primary_metric_col in result_df.columns:
            total = pd.to_numeric(result_df[primary_metric_col], errors="coerce").sum()
            if total and total != 0:
                result_df["percentage_share"] = (pd.to_numeric(result_df[primary_metric_col], errors="coerce") / total) * 100
            else:
                result_df["percentage_share"] = 0.0

        if op == "top_n":
            result_df = result_df.sort_values(by=primary_metric_col, ascending=False)
        elif op == "bottom_n":
            result_df = result_df.sort_values(by=primary_metric_col, ascending=True)
        elif plan.sort and plan.sort.column in result_df.columns:
            result_df = result_df.sort_values(by=plan.sort.column, ascending=(plan.sort.order == "ascending"))
        elif primary_metric_col in result_df.columns:
            result_df = result_df.sort_values(by=primary_metric_col, ascending=False)

        records, cols = _df_to_records(result_df, limit=limit)
        summary = {"groups_count": int(len(result_df)), "rows_returned": len(records)}
        if primary_metric_col in result_df.columns:
            num_vals = pd.to_numeric(result_df[primary_metric_col], errors="coerce").dropna()
            if not num_vals.empty:
                summary[f"total_{primary_metric_col}"] = _clean_value(num_vals.sum())
                summary[f"max_{primary_metric_col}"] = _clean_value(num_vals.max())
                summary[f"min_{primary_metric_col}"] = _clean_value(num_vals.min())
        if records:
            top_rec = records[0]
            summary["top_group"] = {g: top_rec.get(g) for g in plan.group_by}
            summary["top_value"] = top_rec.get(primary_metric_col)
        return records, cols, summary

    if op == "value_counts":
        target = plan.columns[0] if plan.columns else (plan.group_by[0] if plan.group_by else str(work.columns[0]))
        vc = work[target].value_counts(dropna=False).head(limit)
        total = max(len(work), 1)
        rows = [
            {
                target: _clean_value(k),
                "count": int(v),
                "percentage": round((int(v) / total) * 100, 2),
            }
            for k, v in vc.items()
        ]
        return rows, [target, "count", "percentage"], {"column": target, "unique_values": int(work[target].nunique(dropna=True))}

    if op == "describe":
        target_cols = plan.columns if plan.columns else list(work.select_dtypes(include="number").columns)
        if not target_cols:
            target_cols = list(work.columns)
        desc = work[target_cols].describe(include="all").transpose().reset_index()
        desc = desc.rename(columns={"index": "column"})
        records, cols = _df_to_records(desc, limit=100)
        return records, cols, {"columns_described": len(records)}

    if op == "correlation":
        target_cols = plan.columns if plan.columns else list(work.select_dtypes(include="number").columns)
        num_df = work[target_cols].apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all")
        if len(num_df.columns) < 2:
            raise ValueError("At least two numeric columns are required to compute correlation.")
        corr = num_df.corr().reset_index().rename(columns={"index": "column"})
        records, cols = _df_to_records(corr, limit=50)
        return records, cols, {"numeric_columns": list(num_df.columns)}

    if op == "missing_values":
        rows = []
        total_rows = max(len(work), 1)
        for c in work.columns:
            miss = int(work[c].isna().sum())
            rows.append(
                {
                    "column": str(c),
                    "missing_count": miss,
                    "non_null_count": int(work[c].notna().sum()),
                    "missing_percentage": round((miss / total_rows) * 100, 2),
                }
            )
        rows.sort(key=lambda r: r["missing_count"], reverse=True)
        total_missing = sum(r["missing_count"] for r in rows)
        return rows, ["column", "missing_count", "non_null_count", "missing_percentage"], {
            "total_missing_cells": total_missing,
            "total_rows": int(len(work)),
        }

    if op == "duplicates":
        dup_mask = work.duplicated(keep=False)
        dup_count = int(work.duplicated().sum())
        dup_df = work[dup_mask]
        records, cols = _df_to_records(dup_df, limit=limit)
        return records, cols, {"duplicate_rows": dup_count, "total_rows": int(len(work))}

    if op == "outliers":
        target_cols = plan.columns if plan.columns else list(work.select_dtypes(include="number").columns)
        if not target_cols:
            raise ValueError("No numeric columns available for outlier detection.")
        rows = []
        for c in target_cols:
            s = pd.to_numeric(work[c], errors="coerce").dropna()
            if s.empty:
                continue
            q1 = s.quantile(0.25)
            q3 = s.quantile(0.75)
            iqr = q3 - q1
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            out_count = int(((s < lower) | (s > upper)).sum()) if iqr > 0 else 0
            rows.append(
                {
                    "column": str(c),
                    "q1": _clean_value(q1),
                    "q3": _clean_value(q3),
                    "lower_bound": _clean_value(lower),
                    "upper_bound": _clean_value(upper),
                    "outlier_count": out_count,
                }
            )
        return rows, ["column", "q1", "q3", "lower_bound", "upper_bound", "outlier_count"], {
            "total_outliers": sum(r["outlier_count"] for r in rows)
        }

    if op == "date_trend":
        date_col = plan.date_column
        if not date_col:
            for c in work.columns:
                if pd.api.types.is_datetime64_any_dtype(work[c]) or "date" in str(c).lower():
                    date_col = str(c)
                    break
        if not date_col or date_col not in work.columns:
            raise ValueError("A valid date column is required for trend analysis.")

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            work["_parsed_date"] = pd.to_datetime(work[date_col], errors="coerce")
        work = work.dropna(subset=["_parsed_date"])
        if work.empty:
            raise ValueError(f"Column '{date_col}' contains no valid dates.")

        freq_map = {"day": "D", "week": "W", "month": "ME", "quarter": "QE", "year": "YE"}
        freq = freq_map.get(plan.date_granularity, "ME")

        metrics = plan.metrics
        if not metrics:
            num_cols = [c for c in work.select_dtypes(include="number").columns if c != "_parsed_date"]
            metrics = [MetricSpec(column=num_cols[0], aggregation="sum")] if num_cols else [MetricSpec(column=date_col, aggregation="count")]

        work["_period"] = work["_parsed_date"].dt.to_period(freq[0]).astype(str)
        grouped = work.groupby("_period")
        rows = []
        for period, grp in grouped:
            row_dict: Dict[str, Any] = {"period": str(period)}
            for m in metrics:
                row_dict[f"{m.column}_{m.aggregation}"] = _clean_value(_compute_agg_series(grp[m.column], m.aggregation))
            rows.append(row_dict)
        rows.sort(key=lambda r: r["period"])
        cols = ["period"] + [f"{m.column}_{m.aggregation}" for m in metrics]
        return rows[:limit], cols, {"periods_count": len(rows), "date_column": date_col, "granularity": plan.date_granularity}

    if op in ("pivot_table", "cross_tab"):
        if len(plan.group_by) < 2 and len(plan.columns) < 2:
            raise ValueError(f"Operation '{op}' requires at least 2 categorical/group columns.")
        idx_col = plan.group_by[0] if plan.group_by else plan.columns[0]
        col_col = plan.group_by[1] if len(plan.group_by) > 1 else plan.columns[1]
        if op == "cross_tab":
            ct = pd.crosstab(work[idx_col], work[col_col]).reset_index()
        else:
            val_col = plan.metrics[0].column if plan.metrics else work.select_dtypes(include="number").columns[0]
            agg = plan.metrics[0].aggregation if plan.metrics else "sum"
            ct = pd.pivot_table(work, index=idx_col, columns=col_col, values=val_col, aggfunc=agg, fill_value=0).reset_index()
        ct.columns = [str(c) for c in ct.columns]
        records, cols = _df_to_records(ct, limit=limit)
        return records, cols, {"rows": len(records), "index": idx_col, "columns": col_col}

    raise ValueError(f"Unsupported operation '{op}'.")


def compute_kpis_for_df(
    work: pd.DataFrame,
    kpi_items: List[Any],
    notes: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    kpis_out: List[Dict[str, Any]] = []
    for kpi in kpi_items:
        if kpi.column not in work.columns:
            if notes is not None:
                notes.append(f"KPI '{kpi.label}' skipped: column '{kpi.column}' does not exist.")
            continue
        try:
            kpi_df = _apply_filters(work, kpi.filters) if kpi.filters else work
            raw_val = _compute_agg_series(kpi_df[kpi.column], kpi.aggregation)
            kpis_out.append(
                {
                    "label": kpi.label,
                    "column": kpi.column,
                    "aggregation": kpi.aggregation,
                    "format_hint": kpi.format_hint,
                    "value": _clean_value(raw_val),
                }
            )
        except Exception as exc:
            if notes is not None:
                notes.append(f"KPI '{kpi.label}' failed: {exc}")
    return kpis_out


def execute_auto_dashboard_plan(
    df: pd.DataFrame,
    plan: AutoDashboardPlan,
    timezone_str: str = "UTC",
    custom_start: str | None = None,
    custom_end: str | None = None,
) -> Dict[str, Any]:
    total_rows = int(len(df))
    work = df.copy()
    notes = list(plan.unsupported_notes)
    resolved_date_info: Dict[str, Any] | None = None

    if plan.date_range and plan.date_range.preset and plan.date_range.preset != "none":
        date_col = plan.date_range.date_column
        if not date_col:
            for c in work.columns:
                if pd.api.types.is_datetime64_any_dtype(work[c]) or "date" in str(c).lower():
                    date_col = str(c)
                    break
        if not date_col or date_col not in work.columns:
            notes.append("No valid date column found in the dataset to apply the requested time filter.")
        else:
            start_d, end_d, label = resolve_date_preset(
                plan.date_range.preset,
                timezone_str=timezone_str,
                custom_start=custom_start or plan.date_range.start_date,
                custom_end=custom_end or plan.date_range.end_date,
                reference_date=_get_reference_date(),
            )
            work = filter_dataframe_by_date_range(work, date_col, start_d, end_d)
            resolved_date_info = {
                "preset": plan.date_range.preset,
                "label": label,
                "date_column": date_col,
                "start_date": start_d.isoformat() if start_d else None,
                "end_date": end_d.isoformat() if end_d else None,
                "timezone": timezone_str,
            }

    if plan.global_filters:
        try:
            work = _apply_filters(work, plan.global_filters)
        except ValueError as exc:
            notes.append(f"Filter could not be applied: {exc}")

    matched_rows = int(len(work))

    # Compute KPIs deterministically
    kpis_out = compute_kpis_for_df(work, plan.kpis, notes)

    # Compute Charts & Tables deterministically
    charts_out: List[Dict[str, Any]] = []
    tables_out: List[Dict[str, Any]] = []
    for widget in plan.widgets:
        try:
            records, cols, summary = execute_analysis_plan(work, widget.plan)
            if widget.widget_type == "chart":
                viz_spec = None
                if widget.plan.visualization and widget.plan.visualization.type != "none":
                    viz_spec = build_visualization_for_plan(widget.plan.visualization, records)
                elif records and len(cols) >= 2:
                    from app.schemas.models import VisualizationPlan

                    viz_spec = build_visualization_for_plan(
                        VisualizationPlan(type="bar", x=cols[0], y=cols[1], title=widget.title),
                        records,
                    )
                if viz_spec:
                    viz_spec["title"] = widget.title or viz_spec.get("title")
                    charts_out.append(
                        {
                            "title": widget.title,
                            "spec": viz_spec,
                            "summary_metrics": summary,
                            "data": records,
                            "columns": cols,
                        }
                    )
                elif records:
                    tables_out.append(
                        {
                            "title": widget.title,
                            "columns": cols,
                            "rows": records,
                            "summary_metrics": summary,
                        }
                    )
            else:
                tables_out.append(
                    {
                        "title": widget.title,
                        "columns": cols,
                        "rows": records,
                        "summary_metrics": summary,
                    }
                )
        except Exception as exc:
            notes.append(f"Widget '{widget.title}' skipped: {exc}")

    return {
        "resolved_date_range": resolved_date_info,
        "applied_filters": [f.model_dump() for f in plan.global_filters],
        "kpis": kpis_out,
        "charts": charts_out,
        "tables": tables_out,
        "unsupported_notes": notes,
        "matched_rows": matched_rows,
        "total_rows": total_rows,
    }
