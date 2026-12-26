export type CurrencyCode = "TRY" | "USD" | "EUR" | "GBP";

/** Integer minor units (for example, kurus for TRY). Avoid floating-point money math. */
export type MinorAmount = number;

export type TransactionType = "income" | "expense" | "debt_payment" | "saving";
export type TransactionSource = "manual" | "ai_extraction" | "csv_import";
export type AnalysisStatus =
  | "queued"
  | "running"
  | "needs_input"
  | "completed"
  | "failed"
  | "cancelled";
export type CriticStatus = "approved" | "needs_revision" | "needs_user_clarification";
export type RiskSeverity = "info" | "low" | "medium" | "high";
export type RecommendationStatus = "pending" | "accepted" | "rejected" | "deferred";
export type DifficultyLevel = "easy" | "medium" | "hard";

export interface ApiErrorDetail {
  field?: string;
  message: string;
  code?: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  request_id: string;
  details: ApiErrorDetail[];
}

export interface ApiErrorResponse {
  error: ApiErrorBody;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment?: string;
  timestamp: string;
}

export interface CategoryRecord {
  id: string;
  slug: string;
  name: string;
  kind: TransactionType | "both";
  is_system: boolean;
  is_essential: boolean;
  color_token?: string | null;
}

export interface TransactionRecord {
  id: string;
  category_slug: string | null;
  category_id: string | null;
  type: TransactionType;
  description: string;
  amount_minor: MinorAmount;
  currency: CurrencyCode;
  occurred_at: string;
  is_approximate: boolean;
  source: TransactionSource;
  created_at: string;
}

export interface BudgetRecord {
  id: string;
  category_slug: string | null;
  category_id: string | null;
  period_year: number;
  period_month: number;
  limit_minor: MinorAmount;
  currency: CurrencyCode;
}

export interface SavingsGoalRecord {
  id: string;
  title: string;
  target_minor: MinorAmount;
  current_minor: MinorAmount;
  currency: CurrencyCode;
  target_date: string | null;
  status: "active" | "completed" | "paused";
}

export interface CategoryTotalDTO {
  category_slug: string;
  total_minor: MinorAmount;
  share_percent: string;
  transaction_count: number;
}

export interface BudgetVarianceDTO {
  category_slug: string | null;
  limit_minor: MinorAmount;
  actual_minor: MinorAmount;
  variance_minor: MinorAmount;
  utilization_percent: string;
  is_over_budget: boolean;
}

export interface SavingsGoalProgressDTO {
  title: string;
  target_minor: MinorAmount;
  current_minor: MinorAmount;
  remaining_minor: MinorAmount;
  progress_percent: string;
  months_remaining: number | null;
  required_monthly_minor: MinorAmount | null;
}

export interface RiskSignalDTO {
  code: string;
  severity: RiskSeverity;
  evidence_metric: string;
  message_tr: string;
}

export interface DashboardSummaryDTO {
  currency: CurrencyCode;
  period_year: number;
  period_month: number;
  total_income_minor: MinorAmount;
  total_expense_minor: MinorAmount;
  total_debt_payment_minor: MinorAmount;
  total_saving_minor: MinorAmount;
  net_cashflow_minor: MinorAmount;
  savings_rate_percent: string | null;
  debt_to_income_percent: string | null;
  category_totals: CategoryTotalDTO[];
  budget_variances: BudgetVarianceDTO[];
  goal_progress: SavingsGoalProgressDTO[];
  risk_signals: RiskSignalDTO[];
  recent_transactions: TransactionRecord[];
}

export interface ExtractedItemDTO {
  item_id: string;
  type: TransactionType | "saving_goal";
  description: string;
  amount_minor: MinorAmount | null;
  currency: CurrencyCode | null;
  occurred_date: string | null;
  category_slug: string | null;
  is_approximate: boolean;
  duplicate_candidate: boolean;
  confidence: string;
  needs_review: boolean;
}

export interface RecommendationDTO {
  id?: string;
  title: string;
  rationale: string;
  action: string;
  estimated_impact_minor: MinorAmount | null;
  difficulty: DifficultyLevel;
  priority: number;
  target_date: string | null;
  user_status?: RecommendationStatus;
}

export interface AgentTraceDTO {
  agent_name: string;
  model_provider: string;
  model_id: string;
  status: string;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  estimated_cost_usd: string;
}

export interface AnalysisJobDTO {
  job_id: string;
  status: AnalysisStatus;
  currency: CurrencyCode;
  period_start: string | null;
  period_end: string | null;
  clarification_questions: string[];
  extracted_items: ExtractedItemDTO[];
  summary: {
    total_income_minor: MinorAmount;
    total_expense_minor: MinorAmount;
    total_debt_payment_minor: MinorAmount;
    total_saving_minor: MinorAmount;
    net_cashflow_minor: MinorAmount;
    savings_rate_percent: string | null;
    debt_to_income_percent: string | null;
  } | null;
  categories: CategoryTotalDTO[];
  insights: Array<{ title: string; observation: string; interpretation: string; metric_ref: string }>;
  risks: Array<{ code: string; severity: RiskSeverity; evidence: string; message_tr: string }>;
  recommendations: RecommendationDTO[];
  quality: { critic_status: CriticStatus | null; needs_user_review: boolean; issues: string[] } | null;
  report_summary: string | null;
  traces: AgentTraceDTO[];
  errors: Array<{ code: string; message: string }>;
  disclaimer: string;
  created_at: string;
}

export interface CsvPreviewRowDTO {
  row_number: number;
  occurred_at: string | null;
  description: string;
  amount_minor: MinorAmount | null;
  currency: CurrencyCode;
  type: TransactionType;
  category_slug: string | null;
  is_valid: boolean;
  is_duplicate: boolean;
  error_message: string | null;
}

export interface CsvPreviewResponseDTO {
  import_id: string;
  filename: string;
  total_rows: number;
  valid_rows: number;
  duplicate_rows: number;
  invalid_rows: number;
  rows: CsvPreviewRowDTO[];
}

export interface ReportRecordDTO {
  id: string;
  job_id: string | null;
  title: string;
  period_start: string | null;
  period_end: string | null;
  currency: CurrencyCode;
  created_at: string;
}
