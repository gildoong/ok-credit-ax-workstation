export type AgentMode = 'auto' | 'claude' | 'gemini' | 'offline';
export type DisplayNameMode = 'real' | 'alias';

export interface ProductDetail {
  product_code: string;
  display_name: string;
  repayment_type: string;
  rate_min: number;
  rate_max: number;
  limit_min: number;
  limit_max: number;
  terms: string;
  eligibility: string;
}

export interface ExampleQuestion {
  category: string;
  title: string;
  question: string;
  desc: string;
}

export interface MetaResponse {
  month_range: [string, string];
  months: string[];
  obs_months: string[];
  default_ew_range: [string, string];
  data_as_of: string;
  n_loans: number;
  note: string;
  dimensions: string[];
  dimension_labels: Record<string, string>;
  products: string[];
  channels: string[];
  credit_bands: string[];
  products_detail: ProductDetail[];
  credentials: {
    claude: boolean;
    gemini: boolean;
    resolved_auto: string;
  };
  examples: ExampleQuestion[];
}

export interface ToolCallRecord {
  name: string;
  args: Record<string, unknown>;
  error?: boolean;
}

export interface AskResponse {
  answer: string;
  mode: string;
  tool_calls: ToolCallRecord[];
  refused: boolean;
  log_id: string;
  elapsed_ms: number;
}

export interface TrendRow {
  month: string;
  n_loans: number;
  balance_eok: number | null;
  delinquency_balance_pct: number | null;
  delinquency_count_pct: number | null;
  npl_ratio_pct: number | null;
  provision_eok: number | null;
  note?: string;
}

export interface FlowMetric {
  n: number;
  balance_eok: number;
}

export interface DelinquencyFlow {
  month: string;
  caveat: string | null;
  new_delinquency: FlowMetric;
  cured: FlowMetric;
  sold_npl: FlowMetric;
  written_off: FlowMetric;
  prepaid: FlowMetric;
  new_loans: FlowMetric;
  high_credit_balance_share_pct: number;
  note: string;
}

export interface SegmentRow {
  segment: string;
  n_loans: number;
  balance_share_pct: number | null;
  delinquency_balance_pct: number | null;
  delinquency_count_pct: number | null;
  npl_ratio_pct: number | null;
  note?: string;
}

export interface EarlyWarningAlert {
  level: '경보' | '주의' | '관찰';
  product: string;
  channel: string;
  credit_band: string;
  orig_month: string;
  n_loans: number;
  n_delinquent: number;
  early_delinquency_pct: number;
  prior_6m_pct: number | null;
  prior_6m_n: number;
  portfolio_pct: number | null;
  p_value: number | null;
  consecutive_months: number;
}

export interface DashboardResponse {
  selected_month: string;
  selected_by: string;
  ew_range: [string, string];
  trend: {
    definition: string;
    rows: TrendRow[];
  };
  flow: DelinquencyFlow;
  segments: {
    month: string;
    by: string;
    rows: SegmentRow[];
  };
  early_warnings: {
    rule: string;
    orig_from: string;
    orig_to: string;
    mob: number;
    min_n: number;
    alerts: EarlyWarningAlert[];
    n_alerts: number;
  };
  catalog: Record<string, ProductDetail>;
}

export interface WhatIfSummary {
  n_loans: number;
  orig_amount_eok: number;
  midrate_orig_eok: number;
  interest_income_eok: number;
  funding_cost_eok: number;
  variable_cost_eok: number;
  credit_loss_realized_eok: number;
  credit_loss_open_provision_eok: number;
  credit_loss_open_el_eok: number;
  contribution_provision_basis_eok: number;
  contribution_el_basis_eok: number;
  contribution_fullcost_el_basis_eok: number;
  early_delinquency_mob3_pct: number | null;
  avg_rate_pct: number | null;
}

export interface WhatIfResponse {
  scope: {
    orig_from: string;
    orig_to: string;
    as_of: string;
    avg_observed_months: number;
    filters: Record<string, string>;
    action: Record<string, unknown>;
  };
  assumptions: {
    funding_rate_pct: number;
    sell_recovery_pct: number;
    late_interest: string;
    midrate_cap_pct: number;
  };
  baseline: WhatIfSummary;
  scenario: WhatIfSummary;
  delta: {
    n_loans_cut: number;
    orig_amount_cut_eok: number;
    midrate_orig_cut_eok: number;
    forgone_interest_eok: number;
    saved_funding_and_variable_cost_eok: number;
    avoided_loss_provision_basis_eok: number;
    avoided_loss_el_basis_eok: number;
    net_contribution_change_provision_eok: number;
    net_contribution_change_el_eok: number;
    early_delinquency_mob3_pct_change: number | null;
  };
  sensitivity_net_change_el_eok: Array<{
    funding_rate_pct: number;
    sell_recovery_pct: number;
    net_change_el_eok: number;
  }>;
  verdict: string;
  direction: 'up' | 'down' | 'flat' | 'mixed';
  warnings: string[];
  per_100m_orig: {
    net_change_el_eok: number | null;
  };
  definition: string;
  mature_reference?: {
    orig_from?: string;
    orig_to?: string;
    avg_observed_months?: number;
    delta?: WhatIfResponse['delta'];
    verdict?: string;
    per_100m_orig?: { net_change_el_eok: number | null };
    note?: string;
  };
}

export interface AuditLogRow {
  id: string;
  ts: string;
  mode: string;
  refused: boolean;
  question: string;
  answer?: string;
  tool_calls?: ToolCallRecord[];
}
