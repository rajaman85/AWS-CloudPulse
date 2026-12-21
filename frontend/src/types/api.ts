export type DataStatus = "ok" | "empty" | "unavailable" | "error";
export type DataOrigin = "aws_live" | "aws_cached" | "demo" | "unavailable";

export interface UserProfile {
  id: number;
  username: string;
  email?: string | null;
  role: "admin" | "user" | string;
  account_status: string;
  auth_provider: "cognito" | "local_admin" | string;
  mfa_enabled: boolean;
  created_at?: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  username: string;
  email?: string | null;
  role: string;
  auth_provider: string;
  mfa_required: boolean;
  challenge_name?: string | null;
  session?: string | null;
}

export interface ResourceEnvelope<T> {
  status: DataStatus;
  data_origin: DataOrigin;
  is_demo?: boolean;
  region: string;
  retrieved_at?: string | null;
  message: string;
  error_code?: string | null;
  count: number;
  items: T[];
}

export interface Ec2Instance {
  instance_id: string;
  name: string;
  instance_type: string;
  state: string;
  availability_zone: string;
  region: string;
  launch_time?: string | null;
  public_ip?: string | null;
  private_ip?: string | null;
  cpu_utilization_avg?: number | null;
  cpu_note?: string | null;
}

export interface S3Bucket {
  bucket_name: string;
  region: string;
  creation_date?: string | null;
  storage_bytes?: number | null;
  object_count?: number | null;
  storage_note: string;
  versioning_status?: string | null;
  encryption_enabled?: boolean | null;
  public_access_blocked?: boolean | null;
}

export interface EbsVolume {
  volume_id: string;
  volume_type: string;
  size_gb: number;
  state: string;
  availability_zone: string;
  region: string;
  encrypted: boolean;
  attached_instance_id?: string | null;
  attachment_state?: string | null;
  snapshot_count: number;
  latest_snapshot_id?: string | null;
}

export interface RdsInstance {
  db_identifier: string;
  engine: string;
  engine_version?: string | null;
  instance_class: string;
  status: string;
  allocated_storage_gb?: number | null;
  storage_type?: string | null;
  multi_az: boolean;
  region: string;
}

export interface LambdaFunction {
  function_name: string;
  runtime?: string | null;
  memory_mb?: number | null;
  timeout_seconds?: number | null;
  last_modified?: string | null;
  code_size_bytes?: number | null;
  region: string;
}

export interface AccountConnectionStatus {
  connected: boolean;
  connection_id?: number | null;
  credential_source: string;
  region: string;
  account_id_masked?: string | null;
  caller_arn_type?: string | null;
  connection_status?: string | null;
  connected_at?: string | null;
  last_verified_at?: string | null;
  last_synced_at?: string | null;
  message: string;
  error_code?: string | null;
  checked_at: string;
}

export interface ConnectionSummary {
  id: number;
  aws_account_id_masked: string;
  region: string;
  monthly_budget_usd: number;
  connection_status: string;
  last_error?: string | null;
  connected_at?: string | null;
  last_verified_at?: string | null;
  last_synced_at?: string | null;
}

export interface OnboardingStartResponse {
  connection_id: number;
  aws_account_id_masked: string;
  region: string;
  external_id: string;
  platform_role_arn: string;
  recommended_role_name: string;
  cloudformation_quick_create_url: string;
  cloudformation_template_yaml: string;
}

export interface AppSettings {
  aws_region: string;
  aws_profile: string;
  monthly_budget_usd: number;
  cost_explorer_cache_ttl_seconds: number;
  discovery_cache_ttl_seconds: number;
  cloudwatch_cache_ttl_seconds: number;
}

export interface CostTrendPoint {
  period_start: string;
  period_end: string;
  amount: number;
  gross_amount?: number | null;
  credit_amount?: number | null;
  net_amount?: number | null;
  currency: string;
  cost_type: string;
}

export interface ServiceCostBreakdown {
  service: string;
  amount: number;
  gross_amount?: number | null;
  credit_amount?: number | null;
  net_amount?: number | null;
  currency: string;
  percentage: number;
  cost_type: string;
}

export interface RegionCostBreakdown {
  region: string;
  amount: number;
  gross_amount?: number | null;
  credit_amount?: number | null;
  net_amount?: number | null;
  currency: string;
  percentage: number;
  cost_type: string;
}

export interface CostAnalysisResponse {
  status: DataStatus;
  data_origin: DataOrigin;
  is_demo?: boolean;
  granularity: string;
  start_date: string;
  end_date: string;
  currency: string;
  cost_type_label: string;
  current_month_spend?: number | null;
  previous_month_spend?: number | null;
  gross_current_month_spend?: number | null;
  gross_previous_month_spend?: number | null;
  credits_applied_current_month?: number | null;
  credits_applied_previous_month?: number | null;
  net_current_month_spend?: number | null;
  net_previous_month_spend?: number | null;
  month_over_month_delta?: number | null;
  month_over_month_pct?: number | null;
  total_period_spend?: number | null;
  gross_period_spend?: number | null;
  credits_applied_period?: number | null;
  net_period_spend?: number | null;
  retrieved_at?: string | null;
  message: string;
  error_code?: string | null;
  cache_note?: string | null;
  trends: CostTrendPoint[];
  by_service: ServiceCostBreakdown[];
  by_region: RegionCostBreakdown[];
}

export interface MetricPoint {
  timestamp: string;
  value?: number | null;
}

export interface MetricSeries {
  metric_name: string;
  label: string;
  unit: string;
  stat: string;
  available: boolean;
  note?: string | null;
  latest_value?: number | null;
  average_value?: number | null;
  max_value?: number | null;
  datapoints: MetricPoint[];
}

export interface ResourceMetricsResponse {
  status: DataStatus;
  data_origin: DataOrigin;
  is_demo?: boolean;
  resource_type: string;
  resource_id: string;
  region: string;
  time_range: string;
  retrieved_at?: string | null;
  message: string;
  error_code?: string | null;
  limitations: string[];
  series: MetricSeries[];
}

export interface Recommendation {
  rec_key: string;
  resource_id: string;
  resource_type: string;
  reason: string;
  supporting_metrics: Record<string, unknown>;
  observation_period: string;
  current_configuration: string;
  suggested_action: string;
  estimated_monthly_savings_usd?: number | null;
  savings_note: string;
  confidence_level: string;
  risk_level: string;
  console_action_hint: string;
}

export interface RecommendationsResponse {
  status: DataStatus;
  data_origin: DataOrigin;
  is_demo?: boolean;
  region: string;
  retrieved_at?: string | null;
  message: string;
  error_code?: string | null;
  total_estimated_monthly_savings_usd?: number | null;
  count: number;
  items: Recommendation[];
}

export interface SimulationRequest {
  service: "ec2" | "ebs" | "s3" | "rds" | "lambda";
  region: string;
  current_instance_type?: string;
  current_storage_gb: number;
  current_storage_type?: string;
  current_count: number;
  current_hours_per_month: number;
  proposed_instance_type?: string;
  proposed_storage_gb: number;
  proposed_storage_type?: string;
  proposed_count: number;
  proposed_hours_per_month: number;
  monthly_requests: number;
  avg_duration_ms: number;
  current_memory_mb: number;
  proposed_memory_mb: number;
}

export interface SimulationResponse {
  service: string;
  region: string;
  currency: string;
  cost_label: string;
  pricing_source: "aws_pricing_api" | "approximated_reference";
  current_estimated_monthly_usd: number;
  proposed_estimated_monthly_usd: number;
  monthly_difference_usd: number;
  estimated_savings_pct: number;
  assumptions: string[];
  breakdown: Record<string, unknown>;
}

export interface SimulatorCatalog {
  regions: string[];
  ec2_instance_types: string[];
  ebs_volume_types: string[];
  rds_instance_classes: string[];
  s3_storage_classes: string[];
}

export interface BudgetAlertThreshold {
  threshold_pct: number;
  notification_type: string;
  threshold_usd?: number | null;
  triggered: boolean;
}

export interface BudgetItem {
  budget_name: string;
  budget_type: string;
  time_unit: string;
  limit_amount_usd: number;
  actual_spend_usd?: number | null;
  forecasted_spend_usd?: number | null;
  utilization_pct?: number | null;
  remaining_usd?: number | null;
  alerts: BudgetAlertThreshold[];
}

export interface BudgetsResponse {
  status: DataStatus;
  data_origin: DataOrigin;
  is_demo?: boolean;
  configured_target_budget_usd: number;
  actual_month_spend_usd?: number | null;
  retrieved_at?: string | null;
  message: string;
  error_code?: string | null;
  important_notice: string;
  budgets: BudgetItem[];
}

export interface OverviewResponse {
  retrieved_at: string;
  region: string;
  is_demo?: boolean;
  connection: AccountConnectionStatus;
  counts: {
    total_discovered: number | null;
    ec2_total: number | null;
    ec2_running: number | null;
    s3_buckets: number | null;
    ebs_volumes: number | null;
    rds_databases: number | null;
    lambda_functions: number | null;
  };
  service_statuses: Record<string, { status: DataStatus; message: string; error_code?: string | null }>;
  costs: CostAnalysisResponse;
  utilization_snapshot: { name: string; cpu_avg: number }[];
  recommendations: {
    status: DataStatus;
    message: string;
    error_code?: string | null;
    count: number;
    total_estimated_monthly_savings_usd?: number | null;
    recent: Recommendation[];
  };
}

export interface AdminDashboardResponse {
  checked_at: string;
  system_health: {
    api_status: string;
    database_status: string;
    environment: string;
    cognito_configured: boolean;
    platform_region: string;
    platform_role_arn: string;
  };
  user_stats: {
    total_registered_users: number;
    active_users: number;
    pending_verification_users: number;
  };
  connection_stats: {
    connected_aws_accounts: number;
    failed_connections: number;
    disconnected_accounts: number;
    failed_assume_role_events: number;
  };
  usage_stats: {
    successful_logins: number;
    manual_resource_refreshes: number;
  };
  recent_audit_logs: {
    id: number;
    actor: string;
    action: string;
    status: string;
    detail: string;
    created_at?: string | null;
  }[];
  recent_application_logs: string[];
  privacy_notice: string;
}

// ---------------------------------------------------------------------------
// CloudPulse V3 Advanced FinOps Types
// ---------------------------------------------------------------------------

export type ArchServiceType = "ec2" | "s3" | "rds" | "lambda" | "ebs" | "alb" | "cloudfront";

export interface ArchComponent {
  id?: number;
  node_key: string;
  service_type: ArchServiceType;
  label: string;
  region: string;
  pos_x: number;
  pos_y: number;
  config: Record<string, unknown>;
}

export interface ArchConnection {
  id?: number;
  source_node_key: string;
  target_node_key: string;
  relationship_label: string;
}

export interface ComponentCostLine {
  node_key: string;
  label: string;
  service_type: ArchServiceType;
  region: string;
  compute_usd: number;
  storage_usd: number;
  requests_usd: number;
  data_transfer_usd: number;
  monthly_total_usd: number;
  annual_total_usd: number;
  pricing_source: string;
  pricing_last_updated: string;
  assumptions: string[];
}

export interface ArchitectureSuggestion {
  suggestion_id: string;
  node_key: string;
  service_type: string;
  title: string;
  current_config: string;
  suggested_config: string;
  estimated_monthly_delta_usd: number;
  potential_savings_pct: number;
  trade_offs: string;
  confidence: string;
  assumptions: string[];
}

export interface ArchitectureEstimate {
  project_id?: number | null;
  cost_classification: string;
  currency: string;
  total_estimated_monthly_usd: number;
  total_estimated_annual_usd: number;
  pricing_source: string;
  pricing_last_updated: string;
  breakdown: ComponentCostLine[];
  assumptions: string[];
  suggestions: ArchitectureSuggestion[];
}

export interface ArchProjectSummary {
  id: number;
  name: string;
  description: string;
  region: string;
  aws_connection_id?: number | null;
  status: string;
  component_count: number;
  connection_count: number;
  last_estimated_monthly_usd?: number | null;
  created_at: string;
  updated_at: string;
}

export interface ArchProjectDetail {
  id: number;
  name: string;
  description: string;
  region: string;
  aws_connection_id?: number | null;
  status: string;
  components: ArchComponent[];
  connections: ArchConnection[];
  latest_estimate?: ArchitectureEstimate | null;
  created_at: string;
  updated_at: string;
}

export interface ArchServiceTemplate {
  service_type: ArchServiceType;
  display_name: string;
  category: string;
  description: string;
  default_config: Record<string, unknown>;
  fields: {
    key: string;
    label: string;
    type: "select" | "number" | "boolean";
    options?: (string | number)[];
    min?: number;
    max?: number;
  }[];
}

export interface ArchCatalogResponse {
  regions: string[];
  services: ArchServiceTemplate[];
  pricing_note: string;
}

export interface ArchCompareResponse {
  baseline_name: string;
  candidate_name: string;
  baseline_monthly_usd: number;
  candidate_monthly_usd: number;
  monthly_difference_usd: number;
  percentage_change: number;
  baseline_estimate: ArchitectureEstimate;
  candidate_estimate: ArchitectureEstimate;
}

export interface ServiceComparisonRow {
  service_group: string;
  aws_cost_explorer_service: string;
  planned_monthly_usd: number;
  actual_billed_usd?: number | null;
  difference_usd?: number | null;
  deviation_pct?: number | null;
  note: string;
}

export interface PlannedVsActualResponse {
  project_id: number;
  project_name: string;
  status: string;
  data_origin: string;
  cost_scope_notice: string;
  billing_period_start: string;
  billing_period_end: string;
  currency: string;
  planned_monthly_usd: number;
  actual_billed_usd?: number | null;
  forecast_monthly_usd?: number | null;
  difference_usd?: number | null;
  deviation_pct?: number | null;
  service_comparisons: ServiceComparisonRow[];
  explanation: string;
  retrieved_at: string;
}

export interface ServiceCostDelta {
  service: string;
  previous_month_usd: number;
  current_month_usd: number;
  delta_usd: number;
  pct_change?: number | null;
}

export interface BillingOverview {
  status: string;
  data_origin: string;
  is_demo: boolean;
  is_incomplete: boolean;
  incomplete_notice: string;
  currency: string;
  current_month_spend_usd?: number | null;
  previous_month_spend_usd?: number | null;
  gross_current_month_spend_usd?: number | null;
  credits_applied_current_month_usd?: number | null;
  net_current_month_spend_usd?: number | null;
  month_over_month_delta_usd?: number | null;
  month_over_month_pct?: number | null;
  forecasted_monthly_spend_usd?: number | null;
  forecast_source: string;
  top_services: ServiceCostBreakdown[];
  by_region: RegionCostBreakdown[];
  daily_trend: CostTrendPoint[];
  largest_increases: ServiceCostDelta[];
  retrieved_at: string;
  message: string;
}

export interface InvestigationResult {
  id?: number | null;
  question: string;
  main_finding: string;
  supporting_evidence: { label: string; value: string; source: string }[];
  relevant_services: string[];
  possible_causes: string[];
  recommended_actions: string[];
  confidence_level: string;
  engine_mode: string;
  data_origin: string;
  data_status: string;
  is_demo: boolean;
  created_at: string;
}

export interface GuardianThresholdStatus {
  id?: number | null;
  threshold_pct: number;
  metric_type: string;
  threshold_usd: number;
  is_enabled: boolean;
  triggered: boolean;
}

export interface GuardianAlertWarning {
  category: string;
  severity: string;
  title: string;
  message: string;
}

export interface DailyForecastPoint {
  day: string;
  actual_cumulative_usd?: number | null;
  projected_cumulative_usd?: number | null;
  budget_limit_usd: number;
}

export interface GuardianBudgetMonitoring {
  id: number;
  name: string;
  aws_connection_id?: number | null;
  aws_account_label: string;
  monthly_limit_usd: number;
  currency: string;
  email_alerts_enabled: boolean;
  in_app_alerts_enabled: boolean;
  is_active: boolean;
  amount_spent_usd?: number | null;
  remaining_budget_usd?: number | null;
  percentage_consumed?: number | null;
  days_elapsed: number;
  days_remaining_in_period: number;
  days_in_period: number;
  average_daily_spending_usd?: number | null;
  forecasted_eom_spend_usd?: number | null;
  forecast_method: string;
  forecast_explanation: string;
  data_origin: string;
  data_status: string;
  is_incomplete: boolean;
  thresholds: GuardianThresholdStatus[];
  warnings: GuardianAlertWarning[];
  forecast_series: DailyForecastPoint[];
  created_at: string;
  updated_at: string;
}

export interface GuardianOverview {
  status: string;
  data_origin: string;
  is_demo: boolean;
  is_incomplete: boolean;
  incomplete_notice: string;
  important_notice: string;
  budgets: GuardianBudgetMonitoring[];
  unread_notifications: number;
  email_delivery_status: string;
}

export interface NotificationItem {
  id: number;
  budget_id?: number | null;
  aws_connection_id?: number | null;
  category: string;
  severity: string;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationFeed {
  unread_count: number;
  items: NotificationItem[];
}
