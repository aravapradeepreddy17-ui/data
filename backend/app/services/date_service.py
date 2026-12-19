import warnings
from datetime import date, datetime, timedelta
from typing import Optional, Tuple
from zoneinfo import ZoneInfo
import pandas as pd


def resolve_date_preset(
    preset: str,
    timezone_str: str = "UTC",
    custom_start: Optional[str] = None,
    custom_end: Optional[str] = None,
    reference_date: Optional[date] = None,
) -> Tuple[Optional[date], Optional[date], str]:
    if not preset or preset == "none":
        return None, None, "All time"

    try:
        tz = ZoneInfo(timezone_str)
    except Exception:
        tz = ZoneInfo("UTC")

    today = reference_date or datetime.now(tz).date()

    if preset == "today":
        return today, today, "Today"
    if preset == "yesterday":
        y = today - timedelta(days=1)
        return y, y, "Yesterday"
    if preset == "this_week":
        start = today - timedelta(days=today.weekday())
        end = min(start + timedelta(days=6), today)
        return start, end, "This Week"
    if preset == "last_week":
        this_mon = today - timedelta(days=today.weekday())
        start = this_mon - timedelta(days=7)
        end = this_mon - timedelta(days=1)
        return start, end, "Last Week"
    if preset == "this_month":
        start = today.replace(day=1)
        if today.month == 12:
            end = date(today.year, 12, 31)
        else:
            end = date(today.year, today.month + 1, 1) - timedelta(days=1)
        return start, end, "This Month"
    if preset == "last_month":
        first_this = today.replace(day=1)
        end = first_this - timedelta(days=1)
        start = end.replace(day=1)
        return start, end, "Last Month"
    if preset == "this_quarter":
        q_start_month = ((today.month - 1) // 3) * 3 + 1
        start = date(today.year, q_start_month, 1)
        if q_start_month + 3 > 12:
            end = date(today.year, 12, 31)
        else:
            end = date(today.year, q_start_month + 3, 1) - timedelta(days=1)
        return start, end, "This Quarter"
    if preset == "this_year":
        return date(today.year, 1, 1), date(today.year, 12, 31), "This Year"
    if preset == "last_7_days":
        return today - timedelta(days=6), today, "Last 7 Days"
    if preset == "last_30_days":
        return today - timedelta(days=29), today, "Last 30 Days"
    if preset == "custom":
        s = date.fromisoformat(custom_start) if custom_start else None
        e = date.fromisoformat(custom_end) if custom_end else None
        return s, e, "Custom Range"

    return None, None, "All time"


def filter_dataframe_by_date_range(
    df: pd.DataFrame,
    date_column: str,
    start_date: Optional[date],
    end_date: Optional[date],
) -> pd.DataFrame:
    if date_column not in df.columns:
        raise ValueError(f"Date column '{date_column}' does not exist in dataset.")
    if start_date is None and end_date is None:
        return df

    work = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(work[date_column], errors="coerce").dt.date

    mask = parsed.notna()
    if start_date is not None:
        mask = mask & (parsed >= start_date)
    if end_date is not None:
        mask = mask & (parsed <= end_date)
    return work[mask].copy()
