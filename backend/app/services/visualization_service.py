from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd

from app.schemas.models import VisualizationPlan, VisualizationRequest


def build_echarts_spec(
    chart_type: str,
    records: List[Dict[str, Any]],
    x_field: Optional[str] = None,
    y_field: Optional[str] = None,
    series_field: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    if not records or chart_type == "none":
        return None

    df = pd.DataFrame(records)
    if df.empty:
        return None

    cols = list(df.columns)
    if x_field and x_field not in cols:
        return None
    if y_field and y_field not in cols and chart_type != "histogram":
        return None

    x_col = x_field if x_field in cols else cols[0]
    y_col = y_field if y_field in cols else (cols[1] if len(cols) > 1 else cols[0])

    chart_title = title or f"{y_col} by {x_col}".replace("_", " ").title()

    if chart_type in ("bar", "horizontal_bar", "line", "area"):
        if x_col == "metric" and "value" in cols and len(records) == 1:
            return None
        numeric_series = pd.to_numeric(df[y_col], errors="coerce")
        if numeric_series.notna().sum() == 0:
            return None
        x_vals = [str(v) for v in df[x_col].tolist()]
        if not x_vals:
            return None
        y_vals = [round(float(v), 4) if v is not None and pd.notna(v) else 0.0 for v in numeric_series.tolist()]
        is_horizontal = chart_type == "horizontal_bar"
        echart_type = "bar" if chart_type in ("bar", "horizontal_bar") else "line"

        series_obj: Dict[str, Any] = {
            "name": y_col,
            "type": echart_type,
            "data": y_vals,
            "smooth": chart_type in ("line", "area"),
        }
        if chart_type == "area":
            series_obj["areaStyle"] = {"opacity": 0.22}

        option: Dict[str, Any] = {
            "title": {"text": chart_title, "left": "left"},
            "tooltip": {"trigger": "axis"},
            "grid": {"left": "6%", "right": "4%", "bottom": "12%", "containLabel": True},
            "xAxis": {"type": "value" if is_horizontal else "category", **({} if is_horizontal else {"data": x_vals, "axisLabel": {"rotate": 25 if len(x_vals) > 6 else 0}})},
            "yAxis": {"type": "category" if is_horizontal else "value", **({"data": x_vals} if is_horizontal else {})},
            "series": [series_obj],
        }
        return {
            "chart_type": chart_type,
            "title": chart_title,
            "x_column": x_col,
            "y_column": y_col,
            "data": records,
            "option": option,
        }

    if chart_type in ("pie", "donut"):
        pie_data = []
        for _, row in df.iterrows():
            val = pd.to_numeric(row.get(y_col), errors="coerce")
            if pd.notna(val):
                pie_data.append({"name": str(row.get(x_col, "")), "value": round(float(val), 4)})
        if not pie_data:
            return None

        option = {
            "title": {"text": chart_title, "left": "left"},
            "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
            "legend": {"bottom": 0, "type": "scroll"},
            "series": [
                {
                    "name": y_col,
                    "type": "pie",
                    "radius": ["42%", "70%"] if chart_type == "donut" else "68%",
                    "data": pie_data,
                    "emphasis": {"itemStyle": {"shadowBlur": 10, "shadowOffsetX": 0, "shadowColor": "rgba(0,0,0,0.2)"}},
                }
            ],
        }
        return {
            "chart_type": chart_type,
            "title": chart_title,
            "x_column": x_col,
            "y_column": y_col,
            "data": records,
            "option": option,
        }

    if chart_type == "scatter":
        x_nums = pd.to_numeric(df[x_col], errors="coerce")
        y_nums = pd.to_numeric(df[y_col], errors="coerce")
        pts = [
            [round(float(xv), 4), round(float(yv), 4)]
            for xv, yv in zip(x_nums, y_nums)
            if pd.notna(xv) and pd.notna(yv)
        ]
        if not pts:
            return None
        option = {
            "title": {"text": title or f"{y_col} vs {x_col}", "left": "left"},
            "tooltip": {"trigger": "item"},
            "xAxis": {"type": "value", "name": x_col},
            "yAxis": {"type": "value", "name": y_col},
            "series": [{"type": "scatter", "symbolSize": 9, "data": pts}],
        }
        return {
            "chart_type": "scatter",
            "title": title or f"{y_col} vs {x_col}",
            "x_column": x_col,
            "y_column": y_col,
            "data": records,
            "option": option,
        }

    if chart_type == "histogram":
        vals = pd.to_numeric(df[x_col], errors="coerce").dropna().to_numpy()
        if len(vals) == 0:
            return None
        counts, edges = np.histogram(vals, bins=min(15, max(5, int(np.sqrt(len(vals))))))
        labels = [f"{round(edges[i], 2)}–{round(edges[i + 1], 2)}" for i in range(len(counts))]
        option = {
            "title": {"text": title or f"Distribution of {x_col}", "left": "left"},
            "tooltip": {"trigger": "axis"},
            "xAxis": {"type": "category", "data": labels, "axisLabel": {"rotate": 30}},
            "yAxis": {"type": "value", "name": "Frequency"},
            "series": [{"name": "Count", "type": "bar", "data": [int(c) for c in counts]}],
        }
        return {
            "chart_type": "histogram",
            "title": title or f"Distribution of {x_col}",
            "x_column": x_col,
            "y_column": "Frequency",
            "data": [{"bin": l, "count": int(c)} for l, c in zip(labels, counts)],
            "option": option,
        }

    if chart_type == "box":
        target = y_col if pd.api.types.is_numeric_dtype(pd.to_numeric(df[y_col], errors="coerce")) else x_col
        vals = pd.to_numeric(df[target], errors="coerce").dropna()
        if vals.empty:
            return None
        q = [float(vals.min()), float(vals.quantile(0.25)), float(vals.median()), float(vals.quantile(0.75)), float(vals.max())]
        q = [round(v, 4) for v in q]
        option = {
            "title": {"text": title or f"Box Plot of {target}", "left": "left"},
            "tooltip": {"trigger": "item"},
            "xAxis": {"type": "category", "data": [target]},
            "yAxis": {"type": "value"},
            "series": [{"name": target, "type": "boxplot", "data": [q]}],
        }
        return {
            "chart_type": "box",
            "title": title or f"Box Plot of {target}",
            "x_column": target,
            "y_column": "Value",
            "data": [{"column": target, "min": q[0], "q1": q[1], "median": q[2], "q3": q[3], "max": q[4]}],
            "option": option,
        }

    if chart_type in ("heatmap", "correlation"):
        if "column" in df.columns:
            labels = [str(c) for c in df["column"].tolist()]
            num_cols = [c for c in df.columns if c != "column"]
            heat_data = []
            for yi, row in df.iterrows():
                for xi, c in enumerate(num_cols):
                    v = row.get(c, 0.0)
                    heat_data.append([xi, yi, round(float(v), 3) if v is not None and pd.notna(v) else 0.0])
            x_labels = num_cols
            y_labels = labels
        else:
            num_df = df.select_dtypes(include="number")
            if len(num_df.columns) < 2:
                return None
            corr = num_df.corr()
            x_labels = [str(c) for c in corr.columns]
            y_labels = [str(c) for c in corr.index]
            heat_data = []
            for yi, r in enumerate(y_labels):
                for xi, c in enumerate(x_labels):
                    val = corr.loc[r, c]
                    heat_data.append([xi, yi, round(float(val), 3) if pd.notna(val) else 0.0])

        option = {
            "title": {"text": title or "Correlation Matrix", "left": "left"},
            "tooltip": {"position": "top"},
            "grid": {"height": "65%", "top": "14%", "containLabel": True},
            "xAxis": {"type": "category", "data": x_labels, "splitArea": {"show": True}},
            "yAxis": {"type": "category", "data": y_labels, "splitArea": {"show": True}},
            "visualMap": {"min": -1, "max": 1, "calculable": True, "orient": "horizontal", "left": "center", "bottom": "0%"},
            "series": [{"name": "Correlation", "type": "heatmap", "data": heat_data, "label": {"show": True}}],
        }
        return {
            "chart_type": chart_type,
            "title": title or "Correlation Matrix",
            "x_column": "Features",
            "y_column": "Features",
            "data": records,
            "option": option,
        }

    if chart_type in ("stacked_bar", "grouped_bar"):
        if series_field and series_field in df.columns:
            pivoted = df.pivot_table(index=x_col, columns=series_field, values=y_col, aggfunc="sum", fill_value=0)
            x_vals = [str(i) for i in pivoted.index]
            series_list = [
                {
                    "name": str(col),
                    "type": "bar",
                    **({"stack": "total"} if chart_type == "stacked_bar" else {}),
                    "data": [round(float(v), 4) for v in pivoted[col].tolist()],
                }
                for col in pivoted.columns
            ]
        else:
            # Support multi-metric grouped/stacked bar when multiple numeric columns exist
            x_vals = [str(v) for v in df[x_col].tolist()]
            metric_cols = [
                c for c in df.columns
                if c not in (x_col, "date_range", "row_count")
                and pd.to_numeric(df[c], errors="coerce").notna().any()
            ]
            if not metric_cols and y_col in df.columns:
                metric_cols = [y_col]
            series_list = [
                {
                    "name": str(c),
                    "type": "bar",
                    **({"stack": "total"} if chart_type == "stacked_bar" else {}),
                    "data": [round(float(v), 4) if pd.notna(v) else 0.0 for v in pd.to_numeric(df[c], errors="coerce").tolist()],
                }
                for c in metric_cols
            ]
        option = {
            "title": {"text": chart_title, "left": "left"},
            "tooltip": {"trigger": "axis"},
            "legend": {"bottom": 0, "type": "scroll"},
            "grid": {"left": "6%", "right": "4%", "bottom": "14%", "containLabel": True},
            "xAxis": {"type": "category", "data": x_vals, "axisLabel": {"rotate": 25 if len(x_vals) > 6 else 0}},
            "yAxis": {"type": "value"},
            "series": series_list,
        }
        return {
            "chart_type": chart_type,
            "title": chart_title,
            "x_column": x_col,
            "y_column": y_col,
            "data": records,
            "option": option,
        }

    return None


def generate_visualization_from_df(df: pd.DataFrame, req: VisualizationRequest) -> Optional[Dict[str, Any]]:
    ct = req.chart_type
    if ct in ("correlation", "heatmap"):
        num_cols = list(df.select_dtypes(include="number").columns)
        if len(num_cols) < 2:
            raise ValueError("At least two numeric columns are required for a correlation heatmap.")
        corr = df[num_cols].corr().reset_index().rename(columns={"index": "column"})
        return build_echarts_spec(ct, corr.to_dict(orient="records"), title=req.title)

    if ct in ("histogram", "box", "scatter"):
        cols = [c for c in [req.x_column, req.y_column] if c and c in df.columns]
        if not cols:
            num_cols = list(df.select_dtypes(include="number").columns)
            if not num_cols:
                raise ValueError("No numeric columns found for this chart type.")
            cols = num_cols[:2] if ct == "scatter" else [num_cols[0]]
        records = df[cols].dropna().head(500).to_dict(orient="records")
        return build_echarts_spec(
            ct,
            records,
            x_field=req.x_column or cols[0],
            y_field=req.y_column or (cols[1] if len(cols) > 1 else cols[0]),
            title=req.title,
        )

    if not req.x_column or req.x_column not in df.columns:
        raise ValueError("A valid x_column is required.")

    if req.y_column and req.y_column in df.columns:
        if req.series_column and req.series_column in df.columns and ct in ("stacked_bar", "grouped_bar"):
            grouped = df.groupby([req.x_column, req.series_column], as_index=False)[req.y_column].agg(req.aggregation)
            return build_echarts_spec(
                ct,
                grouped.head(req.limit).to_dict(orient="records"),
                x_field=req.x_column,
                y_field=req.y_column,
                series_field=req.series_column,
                title=req.title,
            )
        grouped = df.groupby(req.x_column, as_index=False)[req.y_column].agg(req.aggregation)
        grouped = grouped.sort_values(by=req.y_column, ascending=False).head(req.limit)
        return build_echarts_spec(
            ct,
            grouped.to_dict(orient="records"),
            x_field=req.x_column,
            y_field=req.y_column,
            title=req.title,
        )

    vc = df[req.x_column].value_counts().head(req.limit).reset_index()
    vc.columns = [req.x_column, "count"]
    return build_echarts_spec(ct, vc.to_dict(orient="records"), x_field=req.x_column, y_field="count", title=req.title)


def build_visualization_for_plan(
    plan: VisualizationPlan,
    records: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if not plan or plan.type == "none":
        return None
    return build_echarts_spec(
        chart_type=plan.type,
        records=records,
        x_field=plan.x,
        y_field=plan.y,
        series_field=plan.series,
        title=plan.title,
    )
