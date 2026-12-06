export interface Paged<T> {
  count: number;
  next: string | null;
  previous: string | null;
  page_size: number;
  results: T[];
}

export interface User {
  id: number;
  username: string;
  email: string;
  full_name: string;
  display_name: string;
  phone: string;
  role: number | null;
  role_code: string | null;
  role_name: string | null;
  organization: number | null;
  organization_name: string | null;
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  date_joined: string;
  last_login: string | null;
}

export interface Role {
  id: number;
  code: string;
  name: string;
  description: string;
  level: number;
}

export interface Organization {
  id: number;
  name: string;
  slug: string;
  description: string;
  industry: string;
  is_active: boolean;
}

export interface Connection {
  id: number;
  host: string;
  port: number | null;
  database_name: string;
  username: string;
  ssl_mode: string;
  default_schema: string;
  api_url: string;
  file: string | null;
  status: "UNTESTED" | "OK" | "FAILED";
  last_tested_at: string | null;
  last_test_message: string;
  has_password: boolean;
  has_api_headers: boolean;
}

export interface DataSource {
  id: number;
  name: string;
  description: string;
  source_type: string;
  owner: number | null;
  owner_name: string | null;
  is_active: boolean;
  connection: Connection;
  dataset_count: number;
  created_at: string;
  updated_at: string;
}

export interface DatasetColumn {
  id: number;
  dataset: number;
  name: string;
  data_type: string;
  ordinal_position: number;
  nullable: boolean;
  is_primary_key: boolean;
  is_foreign_key: boolean;
  is_pii: boolean;
  sensitivity: string;
  description: string;
}

export interface Dataset {
  id: number;
  organization: number;
  data_source: number;
  data_source_name: string;
  name: string;
  schema_name: string;
  table_name: string;
  description: string;
  domain: string;
  owner: number | null;
  owner_name: string | null;
  row_count: number;
  column_count: number;
  is_active: boolean;
  last_discovered_at: string | null;
  freshness_column: string;
  freshness_threshold_hours: number;
  last_data_at: string | null;
  freshness_status: "UNKNOWN" | "FRESH" | "STALE";
  freshness_checked_at: string | null;
  tags: string[];
  profile_score: number | null;
  created_at: string;
  updated_at: string;
}

export interface SchemaVersion {
  id: number;
  dataset: number;
  version: number;
  columns_snapshot: Array<Record<string, unknown>>;
  checksum: string;
  created_by_name: string | null;
  created_at: string;
}

export interface ColumnProfile {
  id: number;
  profile: number;
  column_name: string;
  detected_type: string;
  null_count: number;
  null_percentage: number;
  distinct_count: number | null;
  approx_distinct: boolean;
  uniqueness_ratio: number | null;
  min_value: string;
  max_value: string;
  mean_value: number | null;
  median_value: number | null;
  stddev_value: number | null;
  min_length: number | null;
  max_length: number | null;
  avg_length: number | null;
  top_values: Array<{ value: string; count: number }>;
  histogram: Array<{ bin: string; count: number }>;
  is_pii: boolean;
  pattern: string;
}

export interface DataProfile {
  id: number;
  dataset: number;
  dataset_name: string;
  status: "RUNNING" | "SUCCESS" | "FAILED";
  row_count: number;
  column_count: number;
  total_cells: number;
  null_cells: number;
  duplicate_rows: number;
  completeness: number;
  uniqueness: number;
  validity: number;
  consistency: number;
  freshness: number;
  freshness_hours: number | null;
  quality_score: number;
  duration_ms: number;
  error_message: string;
  profiled_by_name: string | null;
  profiled_at: string;
  column_profiles?: ColumnProfile[];
}

export interface QualityRule {
  id: number;
  dataset: number;
  dataset_name: string;
  name: string;
  description: string;
  rule_type: string;
  column_name: string;
  config: Record<string, unknown>;
  severity: string;
  threshold: number;
  is_active: boolean;
  latest_status: string | null;
  latest_score: number | null;
  created_by_name: string | null;
  created_at: string;
}

export interface QualityResult {
  id: number;
  run: number;
  column_name: string;
  failing_rows: number;
  failing_percentage: number;
  sample_failures: Array<string>;
  details: Record<string, unknown>;
}

export interface QualityRun {
  id: number;
  rule: number;
  rule_name: string;
  rule_type: string;
  severity: string;
  dataset: number;
  dataset_name: string;
  status: string;
  score: number;
  threshold: number;
  total_rows: number;
  failing_rows: number;
  message: string;
  executed_by_name: string | null;
  started_at: string;
  finished_at: string | null;
  duration_ms: number;
  results: QualityResult[];
}

export interface Pipeline {
  id: number;
  organization: number;
  name: string;
  description: string;
  source_dataset: number;
  source_dataset_name: string;
  output_table: string;
  transformations: Array<Record<string, unknown>>;
  schedule: string;
  is_active: boolean;
  created_by: number | null;
  created_by_name: string | null;
  last_run_at: string | null;
  next_run_at: string | null;
  last_execution: PipelineExecution | null;
  created_at: string;
  updated_at: string;
}

export interface PipelineExecution {
  id: number;
  pipeline: number;
  pipeline_name: string;
  status: "PENDING" | "RUNNING" | "SUCCESS" | "FAILED";
  trigger: string;
  rows_read: number;
  rows_written: number;
  error_message: string;
  executed_by_name: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number;
}

export interface ExecutionLog {
  id: number;
  execution: number;
  level: string;
  message: string;
  created_at: string;
}

export interface Alert {
  id: number;
  title: string;
  message: string;
  alert_type: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED";
  dataset: number | null;
  dataset_name: string | null;
  pipeline: number | null;
  pipeline_name: string | null;
  source: number | null;
  source_name: string | null;
  metadata: Record<string, unknown>;
  acknowledged_at: string | null;
  resolved_at: string | null;
  created_at: string;
}

export interface AlertSummary {
  open: number;
  by_status: Record<string, number>;
  by_severity: Record<string, number>;
  by_type: Record<string, number>;
}

export interface AuditLog {
  id: number;
  organization: number | null;
  organization_name: string | null;
  user: number | null;
  user_name: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  method: string;
  path: string;
  status_code: number;
  ip_address: string | null;
  user_agent: string;
  request_body: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface Classification {
  id: number;
  organization: number;
  name: string;
  level: number;
  description: string;
  color: string;
  created_at: string;
}

export interface DatasetClassification {
  id: number;
  dataset: number;
  dataset_name: string;
  classification: number;
  classification_name: string;
  reason: string;
  assigned_by_name: string | null;
  assigned_at: string;
}

export interface AccessRequest {
  id: number;
  organization: number;
  dataset: number;
  dataset_name: string;
  requested_by: number;
  requested_by_name: string;
  justification: string;
  requested_access: string;
  status: "PENDING" | "APPROVED" | "REJECTED";
  reviewed_by_name: string | null;
  review_comment: string;
  expires_at: string | null;
  created_at: string;
  decided_at: string | null;
}

export interface DatasetPermission {
  id: number;
  dataset: number;
  dataset_name: string;
  user: number | null;
  user_name: string | null;
  role: number | null;
  role_name: string | null;
  can_read: boolean;
  can_write: boolean;
  can_manage: boolean;
  expires_at: string | null;
  created_at: string;
}

export interface RetentionPolicy {
  id: number;
  organization: number;
  dataset: number;
  dataset_name: string;
  retention_days: number;
  action: string;
  date_column: string;
  is_active: boolean;
  last_enforced_at: string | null;
  last_enforced_rows: number;
  created_at: string;
}

export interface LineageNode {
  id: number;
  type: string;
  label: string;
  dataset_id: number | null;
  pipeline_id: number | null;
  metadata: Record<string, unknown>;
}

export interface LineageEdge {
  id: number;
  source: number;
  target: number;
  type: string;
  label: string;
  metadata: Record<string, unknown>;
}

export interface LineageGraph {
  nodes: LineageNode[];
  edges: LineageEdge[];
}

export interface AnalyticsOverview {
  datasets: number;
  columns: number;
  data_sources: number;
  pipelines: number;
  quality_rules: number;
  quality_runs_30d: number;
  open_alerts: number;
  critical_alerts: number;
  total_rows: number;
  avg_quality_score: number;
  profiles: number;
  datasets_by_domain: Record<string, number>;
  sources_by_type: Record<string, number>;
  quality_by_status: Record<string, number>;
  alerts_by_severity: Record<string, number>;
  stale_datasets: number;
  freshness_configured: number;
  schema_changes_30d: number;
  lineage_nodes: number;
  lineage_edges: number;
}

export interface QualityTrendPoint {
  date: string;
  avg_score: number;
  avg_completeness: number;
  runs: number;
}
