export interface ColumnSchema {
  name: string;
  dtype: string;
  semantic_type: "numerical" | "categorical" | "datetime" | "boolean" | "text";
  domain_role?: string;
}

export interface ColumnProfile {
  name: string;
  dtype: string;
  semantic_type: string;
  non_null_count: number;
  missing_count: number;
  missing_percentage: number;
  unique_count: number;
  min?: string | number | null;
  max?: string | number | null;
  mean?: number | null;
  median?: number | null;
  std?: number | null;
  top_values: { value: unknown; count: number }[];
  outlier_count: number;
}

export interface QualityIssue {
  severity: "info" | "warning" | "critical";
  category: string;
  column?: string | null;
  description: string;
  affected_count: number;
  suggested_action?: string | null;
}

export interface DatasetProfile {
  dataset_id: string;
  row_count: number;
  column_count: number;
  duplicate_row_count: number;
  empty_row_count: number;
  empty_column_names: string[];
  total_missing_cells: number;
  missing_cell_percentage: number;
  quality_score: number;
  columns: ColumnProfile[];
  issues: QualityIssue[];
  correlation_matrix?: Record<string, Record<string, number>> | null;
}

export interface DatasetMetadata {
  dataset_id: string;
  owner_id: string;
  name: string;
  description: string;
  original_filename: string;
  file_format: "csv" | "xlsx" | "xls";
  active_version: "original" | "cleaned";
  cleaned_storage_path?: string | null;
  file_size_bytes: number;
  row_count: number;
  column_count: number;
  worksheet_name?: string | null;
  available_worksheets: string[];
  schema_columns: ColumnSchema[];
  profile_summary?: DatasetProfile | null;
  processing_status: string;
  rag_status: string;
  created_at: string;
  updated_at: string;
}

export interface DatasetPreview {
  dataset_id: string;
  version: string;
  columns: string[];
  rows: Record<string, unknown>[];
  total_rows: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface VisualizationSpec {
  chart_type: string;
  title: string;
  x_column?: string;
  y_column?: string;
  data: Record<string, unknown>[];
  option: Record<string, unknown>;
}

export interface AnalysisResult {
  analysis_id: string;
  conversation_id?: string | null;
  dataset_id: string;
  question: string;
  intent: string;
  structured_plan: Record<string, unknown>;
  direct_answer: string;
  key_findings: string[];
  methodology: string;
  additional_insights: string[];
  suggested_followups: string[];
  data: Record<string, unknown>[];
  columns: string[];
  summary_metrics: Record<string, unknown>;
  kpis?: AutoDashboardKpi[];
  charts?: AutoDashboardChart[];
  show_table?: boolean;
  dashboard?: {
    title?: string;
    description?: string;
    resolved_date_range?: {
      preset?: string;
      label?: string;
      date_column?: string;
      start_date?: string | null;
      end_date?: string | null;
    } | null;
    applied_filters?: Array<{ column: string; operator: string; value?: unknown }>;
    tables?: AutoDashboardTable[];
    unsupported_notes?: string[];
    matched_rows?: number;
    total_rows?: number;
  } | null;
  visualization?: VisualizationSpec | null;
  rag_context_used: string[];
  status: "success" | "failed" | "insufficient_data";
  error_message?: string | null;
  created_at: string;
}

export interface DashboardCard {
  card_id: string;
  title: string;
  card_type: "kpi" | "chart" | "table" | "text";
  w: number;
  h: number;
  order: number;
  config: Record<string, unknown>;
}

export interface DashboardRecord {
  dashboard_id: string;
  user_id: string;
  dataset_id: string;
  title: string;
  description: string;
  cards: DashboardCard[];
  created_at: string;
  updated_at: string;
}

export interface ReportRecord {
  report_id: string;
  user_id: string;
  dataset_id: string;
  analysis_id?: string | null;
  title: string;
  format: "pdf" | "csv" | "xlsx";
  created_at: string;
}

export interface AutoDashboardKpi {
  label: string;
  column: string;
  aggregation: string;
  format_hint: "currency" | "number" | "percentage";
  value: number | string | null;
}

export interface AutoDashboardChart {
  title: string;
  spec: VisualizationSpec;
  summary_metrics: Record<string, unknown>;
  data: Record<string, unknown>[];
  columns: string[];
}

export interface AutoDashboardTable {
  title: string;
  columns: string[];
  rows: Record<string, unknown>[];
  summary_metrics: Record<string, unknown>;
}

export interface AutoDashboardResponse {
  dataset_id: string;
  question: string;
  title: string;
  description: string;
  resolved_date_range?: {
    preset: string;
    label: string;
    date_column: string;
    start_date: string | null;
    end_date: string | null;
    timezone: string;
  } | null;
  applied_filters: Array<{ column: string; operator: string; value?: unknown }>;
  kpis: AutoDashboardKpi[];
  charts: AutoDashboardChart[];
  tables: AutoDashboardTable[];
  insights: string[];
  summary_explanation: string;
  unsupported_notes: string[];
  suggested_followups: string[];
  plan: Record<string, unknown>;
  matched_rows: number;
  total_rows: number;
  generated_at: string;
}
