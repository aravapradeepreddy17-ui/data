from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


# --- Auth & User ---
class AuthVerifyResponse(BaseModel):
    uid: str
    email: Optional[str] = None
    name: Optional[str] = None
    auth_mode: str


class UserProfile(BaseModel):
    uid: str
    email: Optional[str] = None
    name: Optional[str] = None
    theme: str = "light"
    created_at: str
    updated_at: str


class UserPreferencesUpdate(BaseModel):
    name: Optional[str] = None
    theme: Optional[Literal["light", "dark"]] = None


# --- Datasets ---
class ColumnSchema(BaseModel):
    name: str
    dtype: str
    semantic_type: Literal["numerical", "categorical", "datetime", "boolean", "text"]
    domain_role: Literal[
        "date",
        "monetary",
        "quantity",
        "transaction_type",
        "product_or_category",
        "inventory_inflow",
        "inventory_outflow",
        "identifier",
        "general",
    ] = "general"


class ColumnRoleUpdateRequest(BaseModel):
    roles: Dict[str, str]


class DatasetMetadata(BaseModel):
    dataset_id: str
    owner_id: str
    name: str
    description: str = ""
    original_filename: str
    file_format: Literal["csv", "xlsx", "xls"]
    storage_path: str
    cleaned_storage_path: Optional[str] = None
    active_version: Literal["original", "cleaned"] = "original"
    file_size_bytes: int
    row_count: int
    column_count: int
    worksheet_name: Optional[str] = None
    available_worksheets: List[str] = Field(default_factory=list)
    schema_columns: List[ColumnSchema] = Field(default_factory=list)
    profile_summary: Optional[Dict[str, Any]] = None
    processing_status: Literal["uploaded", "profiled", "indexed", "error"] = "uploaded"
    rag_status: Literal["not_indexed", "indexing", "indexed", "error"] = "not_indexed"
    created_at: str
    updated_at: str


class DatasetPreviewResponse(BaseModel):
    dataset_id: str
    version: str
    columns: List[str]
    rows: List[Dict[str, Any]]
    total_rows: int
    page: int
    page_size: int
    total_pages: int


class DatasetRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)


class WorksheetSelectRequest(BaseModel):
    worksheet_name: str = Field(min_length=1)


# --- Profiling ---
class ColumnProfile(BaseModel):
    name: str
    dtype: str
    semantic_type: str
    non_null_count: int
    missing_count: int
    missing_percentage: float
    unique_count: int
    min: Optional[Any] = None
    max: Optional[Any] = None
    mean: Optional[float] = None
    median: Optional[float] = None
    std: Optional[float] = None
    top_values: List[Dict[str, Any]] = Field(default_factory=list)
    outlier_count: int = 0


class QualityIssue(BaseModel):
    severity: Literal["info", "warning", "critical"]
    category: str
    column: Optional[str] = None
    description: str
    affected_count: int = 0
    suggested_action: Optional[str] = None


class DatasetProfile(BaseModel):
    dataset_id: str
    row_count: int
    column_count: int
    duplicate_row_count: int
    empty_row_count: int
    empty_column_names: List[str] = Field(default_factory=list)
    total_missing_cells: int
    missing_cell_percentage: float
    quality_score: float
    columns: List[ColumnProfile]
    issues: List[QualityIssue]
    correlation_matrix: Optional[Dict[str, Dict[str, float]]] = None


# --- Cleaning ---
class CleaningOperation(BaseModel):
    operation: Literal[
        "impute_mean",
        "impute_median",
        "impute_mode",
        "ffill",
        "bfill",
        "interpolate",
        "drop_missing_rows",
        "drop_missing_columns",
        "remove_duplicates",
        "convert_dtype",
        "rename_column",
        "remove_columns",
        "reorder_columns",
        "standardize_categorical",
        "parse_dates",
        "filter_rows",
        "sort_records",
        "minmax_scale",
        "standardize_scale",
        "normalize_scale",
    ]
    columns: List[str] = Field(default_factory=list)
    params: Dict[str, Any] = Field(default_factory=dict)


class CleanDatasetRequest(BaseModel):
    operations: List[CleaningOperation] = Field(min_length=1)
    preview_only: bool = False
    save_as_cleaned: bool = True


class CleaningPreviewResponse(BaseModel):
    dataset_id: str
    preview_only: bool
    rows_before: int
    rows_after: int
    columns_before: int
    columns_after: int
    operations_applied: List[str]
    preview_columns: List[str]
    preview_rows: List[Dict[str, Any]]
    version_saved: Optional[str] = None


class CleaningHistoryEntry(BaseModel):
    history_id: str
    dataset_id: str
    user_id: str
    operations: List[Dict[str, Any]]
    summary: List[str]
    rows_before: int
    rows_after: int
    columns_before: int
    columns_after: int
    created_at: str


# --- RAG ---
class RagIngestResponse(BaseModel):
    dataset_id: str
    status: str
    chunks_indexed: int
    embedding_provider: str


class RagRetrieveRequest(BaseModel):
    dataset_id: str
    query: str = Field(min_length=1)
    top_k: int = Field(default=6, ge=1, le=20)


class RagChunkResult(BaseModel):
    chunk_id: str
    chunk_type: str
    score: float
    text: str
    metadata: Dict[str, Any]


class RagRetrieveResponse(BaseModel):
    dataset_id: str
    query: str
    results: List[RagChunkResult]


class RagStatusResponse(BaseModel):
    dataset_id: str
    rag_status: str
    chunks_count: int = 0


# --- Analysis & Planning ---
class MetricSpec(BaseModel):
    column: str
    aggregation: Literal["sum", "mean", "avg", "median", "min", "max", "count", "nunique", "std"]


class FilterSpec(BaseModel):
    column: str
    operator: Literal["eq", "neq", "gt", "gte", "lt", "lte", "contains", "in", "is_null", "not_null"]
    value: Optional[Any] = None


class SortSpec(BaseModel):
    column: str
    order: Literal["ascending", "descending"] = "descending"


class VisualizationPlan(BaseModel):
    type: Literal[
        "bar",
        "horizontal_bar",
        "line",
        "area",
        "pie",
        "donut",
        "scatter",
        "histogram",
        "box",
        "heatmap",
        "correlation",
        "stacked_bar",
        "grouped_bar",
        "none",
    ] = "none"
    x: Optional[str] = None
    y: Optional[str] = None
    series: Optional[str] = None
    title: Optional[str] = None


class DateRangeFilter(BaseModel):
    preset: Optional[
        Literal[
            "today",
            "yesterday",
            "this_week",
            "last_week",
            "this_month",
            "last_month",
            "this_quarter",
            "this_year",
            "last_7_days",
            "last_30_days",
            "custom",
            "none",
        ]
    ] = "none"
    date_column: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None


class KpiPlanItem(BaseModel):
    label: str
    column: str
    aggregation: Literal["sum", "mean", "avg", "median", "min", "max", "count", "nunique"]
    format_hint: Literal["currency", "number", "percentage"] = "number"
    filters: List[FilterSpec] = Field(default_factory=list)


class AnalysisPlan(BaseModel):
    intent: Literal[
        "exploration",
        "filtering",
        "aggregation",
        "statistical",
        "trend",
        "comparison",
        "data_quality",
        "visualization",
        "multi_step",
        "unsupported",
    ]
    dataset_id: str
    operation: Literal[
        "dataset_info",
        "head",
        "tail",
        "filter",
        "sort",
        "group_by",
        "aggregate",
        "value_counts",
        "describe",
        "correlation",
        "missing_values",
        "duplicates",
        "outliers",
        "date_trend",
        "period_comparison",
        "percentage_share",
        "top_n",
        "bottom_n",
        "pivot_table",
        "cross_tab",
        "unsupported",
    ]
    columns: List[str] = Field(default_factory=list)
    group_by: List[str] = Field(default_factory=list)
    metrics: List[MetricSpec] = Field(default_factory=list)
    filters: List[FilterSpec] = Field(default_factory=list)
    sort: Optional[SortSpec] = None
    limit: Optional[int] = Field(default=20, ge=1, le=500)
    date_column: Optional[str] = None
    date_granularity: Literal["day", "week", "month", "quarter", "year"] = "month"
    date_range: Optional[DateRangeFilter] = None
    compare_date_range: Optional[DateRangeFilter] = None
    kpis: List[KpiPlanItem] = Field(default_factory=list)
    show_table: bool = False
    is_dashboard: bool = False
    visualization: Optional[VisualizationPlan] = None
    explanation: str = ""
    limitation_reason: Optional[str] = None


class AnalysisChatRequest(BaseModel):
    dataset_id: str
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: Optional[str] = None
    request_id: Optional[str] = None
    version: Literal["original", "cleaned"] = "original"


class AnalysisExecuteRequest(BaseModel):
    dataset_id: str
    plan: AnalysisPlan
    question: Optional[str] = None
    version: Literal["original", "cleaned"] = "original"


class AnalysisResult(BaseModel):
    analysis_id: str
    conversation_id: Optional[str] = None
    dataset_id: str
    question: str
    intent: str
    structured_plan: Dict[str, Any]
    direct_answer: str
    key_findings: List[str] = Field(default_factory=list)
    methodology: str = ""
    additional_insights: List[str] = Field(default_factory=list)
    suggested_followups: List[str] = Field(default_factory=list)
    data: List[Dict[str, Any]] = Field(default_factory=list)
    columns: List[str] = Field(default_factory=list)
    summary_metrics: Dict[str, Any] = Field(default_factory=dict)
    kpis: List[Dict[str, Any]] = Field(default_factory=list)
    charts: List[Dict[str, Any]] = Field(default_factory=list)
    show_table: bool = True
    dashboard: Optional[Dict[str, Any]] = None
    visualization: Optional[Dict[str, Any]] = None
    rag_context_used: List[str] = Field(default_factory=list)
    llm_provider: str = "gemini"
    status: Literal["success", "failed", "insufficient_data"] = "success"
    error_message: Optional[str] = None
    created_at: str


# --- Visualizations ---
class VisualizationRequest(BaseModel):
    dataset_id: str
    chart_type: Literal[
        "bar",
        "horizontal_bar",
        "line",
        "area",
        "pie",
        "donut",
        "scatter",
        "histogram",
        "box",
        "heatmap",
        "correlation",
        "stacked_bar",
        "grouped_bar",
    ]
    x_column: Optional[str] = None
    y_column: Optional[str] = None
    series_column: Optional[str] = None
    aggregation: Literal["sum", "mean", "median", "min", "max", "count"] = "sum"
    title: Optional[str] = None
    limit: int = Field(default=25, ge=1, le=200)
    version: Literal["original", "cleaned"] = "original"


# --- Dashboards ---
class DashboardCard(BaseModel):
    card_id: str
    title: str
    card_type: Literal["kpi", "chart", "table", "text"]
    w: int = Field(default=6, ge=1, le=12)
    h: int = Field(default=4, ge=1, le=12)
    order: int = 0
    config: Dict[str, Any] = Field(default_factory=dict)


class DashboardCreate(BaseModel):
    dataset_id: str
    title: str = Field(min_length=1, max_length=120)
    description: str = ""
    cards: List[DashboardCard] = Field(default_factory=list)


class DashboardUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = None
    cards: Optional[List[DashboardCard]] = None


# --- Reports ---
class ReportGenerateRequest(BaseModel):
    dataset_id: str
    analysis_id: Optional[str] = None
    format: Literal["pdf", "csv", "xlsx"] = "pdf"
    title: Optional[str] = None
    version: Literal["original", "cleaned"] = "original"


# --- Automatic Natural-Language Dashboard ---
class DashboardWidgetPlan(BaseModel):
    title: str
    widget_type: Literal["chart", "table"] = "chart"
    plan: AnalysisPlan


class AutoDashboardPlan(BaseModel):
    title: str
    description: str = ""
    date_range: Optional[DateRangeFilter] = None
    global_filters: List[FilterSpec] = Field(default_factory=list)
    kpis: List[KpiPlanItem] = Field(default_factory=list)
    widgets: List[DashboardWidgetPlan] = Field(default_factory=list)
    unsupported_notes: List[str] = Field(default_factory=list)


class AutoDashboardRequest(BaseModel):
    dataset_id: str
    question: str = Field(min_length=1, max_length=2000)
    timezone: str = "UTC"
    version: Literal["original", "cleaned"] = "original"
    previous_plan: Optional[AutoDashboardPlan] = None
    conversation_history: List[Dict[str, str]] = Field(default_factory=list)
    custom_start_date: Optional[str] = None
    custom_end_date: Optional[str] = None


class AutoDashboardResponse(BaseModel):
    dataset_id: str
    question: str
    title: str
    description: str
    resolved_date_range: Optional[Dict[str, Any]] = None
    applied_filters: List[Dict[str, Any]] = Field(default_factory=list)
    kpis: List[Dict[str, Any]] = Field(default_factory=list)
    charts: List[Dict[str, Any]] = Field(default_factory=list)
    tables: List[Dict[str, Any]] = Field(default_factory=list)
    insights: List[str] = Field(default_factory=list)
    summary_explanation: str = ""
    unsupported_notes: List[str] = Field(default_factory=list)
    suggested_followups: List[str] = Field(default_factory=list)
    plan: Dict[str, Any]
    matched_rows: int
    total_rows: int
    generated_at: str
