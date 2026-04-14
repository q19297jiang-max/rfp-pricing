// User Types
export interface User {
  id: number;
  username: string;
  email: string;
  role: 'admin' | 'sales' | 'bank_user' | 'bank_executive' | 'finance' | 'architect' | 'bank_admin';
  is_active: boolean;
  created_at: string;
}

export interface UserCreate {
  username: string;
  email: string;
  password: string;
  role?: string;
}

export interface UserUpdate {
  email?: string;
  role?: string;
  is_active?: boolean;
}

export interface UserLogin {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

// Pricing Catalog Types
export interface PricingCategory {
  id: number;
  name: string;
  description?: string;
  parent_id?: number;
  level: number;
  created_at: string;
  updated_at?: string;
  children?: PricingCategory[];
  pricing_items?: PricingItem[];
}

export interface PricingItem {
  id: number;
  category_id: number;
  sku?: string;
  name: string;
  description?: string;
  vendor?: string;
  price: number;
  currency: string;
  region?: string;
  cost_type: 'hardware' | 'software' | 'cloud' | 'man_day';
  unit: string;
  effective_date: string;
  expiry_date?: string;
  is_active: boolean;
  created_at: string;
  updated_at?: string;
}

export interface PricingItemCreate {
  category_id: number;
  sku?: string;
  name: string;
  description?: string;
  vendor?: string;
  price: number;
  currency?: string;
  region?: string;
  cost_type: 'hardware' | 'software' | 'cloud' | 'man_day';
  unit?: string;
  effective_date?: string;
  expiry_date?: string;
  is_active?: boolean;
}

// Margin Rules Types
export interface MarginRule {
  id: number;
  rule_code?: string;
  rule_name: string;
  description?: string;
  priority: number;
  conditions?: Record<string, unknown>;
  action?: Record<string, unknown>;
  is_active: boolean;
  status: 'draft' | 'in_review' | 'released' | 'archived';
  reviewed_by?: number;
  reviewed_at?: string;
  released_by?: number;
  released_at?: string;
  active_from: string;
  active_until?: string;
  created_at: string;
  updated_at?: string;
}

export interface MarginRuleCreate {
  rule_name: string;
  description?: string;
  priority?: number;
  conditions?: Record<string, unknown>;
  action?: Record<string, unknown>;
  is_active?: boolean;
  status?: 'draft' | 'in_review' | 'released' | 'archived';
  active_from?: string;
  active_until?: string;
}

export interface MarginRuleApplication {
  id: number;
  rule_id: number;
  project_id: number;
  quotation_id: number;
  applied_by: number;
  previous_margin_percentage?: number;
  applied_margin_percentage: number;
  projected_revenue: number;
  projected_cogs: number;
  projected_profit: number;
  applied_at: string;
}

export interface MarginRulePLSummary {
  application_count: number;
  total_revenue: number;
  total_cogs: number;
  total_profit: number;
  profit_margin_pct: number;
}

export type MarginRuleBindingTargetType = 'global' | 'project' | 'quotation';

export interface MarginRuleBindingCreate {
  priority_override?: number;
  is_enabled?: boolean;
  active_from?: string;
  active_until?: string;
}

export interface MarginRuleBinding {
  id: number;
  rule_id: number;
  target_type: MarginRuleBindingTargetType;
  target_id?: number;
  priority_override?: number;
  is_enabled: boolean;
  active_from: string;
  active_until?: string;
  created_by: number;
  created_at: string;
  updated_at?: string;
}

// Project Types
export interface Project {
  id: number;
  project_code?: string;
  name: string;
  customer_name: string;
  region?: string;
  opportunity_type?: string;
  rfp_pricing_model: 'license' | 'managed_service';
  card_volume_forecast_5y: number;
  card_volume_forecast_10y: number;
  transaction_volume_forecast_5y: number;
  transaction_volume_forecast_10y: number;
  status: 'draft' | 'under_review' | 'submitted' | 'won' | 'lost' | 'archived';
  owner_id: number;
  assigned_to?: number;
  deadline?: string;
  // Dual-portal fields
  side?: 'bank' | 'vendor';
  rfp_project_id?: number;
  vendor_user_id?: number;
  created_at: string;
  updated_at?: string;
  // Workflow state fields — used by dashboard stage calculation
  rfp_status?: string;
  workflow_state?: string;
  // Approval stage of the latest baseline: 'technical' | 'executive' | 'approved' | 'rejected' | 'changes_requested' | null
  baseline_stage?: string | null;
}

export interface ProjectCreate {
  name: string;
  customer_name: string;
  region?: string;
  opportunity_type?: string;
  rfp_pricing_model?: 'license' | 'managed_service';
  card_volume_forecast_5y?: number;
  card_volume_forecast_10y?: number;
  transaction_volume_forecast_5y?: number;
  transaction_volume_forecast_10y?: number;
  status?: string;
  assigned_to?: number;
  deadline?: string;
}

export interface Document {
  id: number;
  project_id: number;
  filename: string;
  file_type: string;
  file_size?: number;
  s3_key: string;
  uploaded_at: string;
  parsed_at?: string;
  parse_status: string;
  extracted_data?: Record<string, unknown>;
}

// Quotation Types
export interface Quotation {
  id: number;
  quotation_code?: string;
  project_id: number;
  version_number: number;
  otc_factor: number;
  mrc_factor: number;
  otc_amount: number;
  mrc_amount: number;
  contract_duration_years: number;
  subtotal: number;
  price_before_discount: number;
  discount_percentage: number;
  margin_percentage?: number;
  total_price: number;
  baseline_source?: string;
  baseline_sample_size?: number;
  currency: string;
  status: 'draft' | 'approved' | 'sent';
  applied_margin_rule_id?: number;
  applied_margin_rule_name?: string;
  applied_margin_rule_applied_at?: string;
  created_by: number;
  created_at: string;
  updated_at?: string;
  sent_at?: string;
  line_items?: QuotationLineItem[];
}

export interface QuotationLineItem {
  id: number;
  quotation_id: number;
  sku?: string;
  name: string;
  description?: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  category?: string;
  cost_type: 'hardware' | 'software' | 'cloud' | 'man_day';
  pricing_item_id?: number;
  created_at: string;
}

export interface QuotationCreate {
  project_id: number;
  otc_factor?: number;
  mrc_factor?: number;
  discount_percentage?: number;
  margin_percentage?: number;
  currency?: string;
}

export interface QuotationUpdate {
  otc_factor?: number;
  mrc_factor?: number;
  otc_amount?: number;
  mrc_amount?: number;
  contract_duration_years?: number;
  discount_percentage?: number;
  margin_percentage?: number;
  status?: 'draft' | 'approved' | 'sent';
}

export interface ResourceSizingAssumptions {
  otc_per_card_factor: number;
  mrc_per_transaction_factor: number;
  source: 'default' | 'configured';
}

// Dashboard Types
export interface DashboardStats {
  active_projects: number;
  pending_quotations: number;
  win_rate: number;
  total_quotation_value: number;
}

// Finance Intelligence Types
export interface FinanceIntelligenceKpis {
  net_revenue: number;
  total_cogs: number;
  gross_profit: number;
  gross_margin_pct: number;
  pending_revenue: number;
  weighted_pipeline: number;
  win_rate: number;
  average_quote_value: number;
  active_projects: number;
}

export interface FinanceIntelligenceScorecard {
  metric: string;
  actual: number;
  target: number;
  unit: string;
  variance_pct: number;
  status: 'good' | 'warn' | 'bad';
  insight: string;
}

export interface FinanceIntelligencePLBridgeItem {
  stage: string;
  value: number;
}

export interface FinanceIntelligenceSummary {
  period_days: number;
  kpis: FinanceIntelligenceKpis;
  scorecards: FinanceIntelligenceScorecard[];
  pl_bridge: FinanceIntelligencePLBridgeItem[];
}

export interface FinanceIntelligenceTrendPoint {
  period: string;
  net_revenue: number;
  gross_profit: number;
  quotation_count: number;
}

export interface FinanceIntelligenceTrends {
  period_days: number;
  points: FinanceIntelligenceTrendPoint[];
}

export interface FinanceIntelligenceFunnelStage {
  name: string;
  count: number;
}

export interface FinanceIntelligenceFunnel {
  period_days: number;
  stages: FinanceIntelligenceFunnelStage[];
  conversion: {
    project_to_quote_pct: number;
    quote_to_approved_pct: number;
    approved_to_win_pct: number;
  };
}

export interface FinanceIntelligenceAlert {
  severity: 'good' | 'warn' | 'bad';
  title: string;
  message: string;
  action: string;
}

export interface FinanceIntelligenceAlerts {
  period_days: number;
  alerts: FinanceIntelligenceAlert[];
}

export interface FinanceIntelligenceSegmentItem {
  segment: string;
  revenue: number;
  gross_profit: number;
  gross_margin_pct: number;
  quote_count: number;
  win_rate: number;
}

export interface FinanceIntelligenceSegments {
  period_days: number;
  dimension: 'region' | 'channel' | 'owner';
  items: FinanceIntelligenceSegmentItem[];
}

export interface FinanceIntelligenceScenario {
  revenue: number;
  gross_profit: number;
  gross_margin_pct: number;
}

export interface FinanceIntelligenceForecast {
  period_days: number;
  base: FinanceIntelligenceScenario;
  upside: FinanceIntelligenceScenario;
  downside: FinanceIntelligenceScenario;
  assumptions: {
    base_win_probability: number;
    upside_win_probability: number;
    downside_win_probability: number;
  };
}

export interface FinanceIntelligenceDrilldownRow {
  quotation_id: number;
  project_id: number;
  project_name: string;
  customer_name: string;
  region: string;
  channel: string;
  status: string;
  revenue: number;
  gross_profit: number;
  gross_margin_pct: number;
  discount_pct: number;
  created_at: string;
}

export interface FinanceIntelligenceDrilldown {
  period_days: number;
  rows: FinanceIntelligenceDrilldownRow[];
}

export interface FinanceIntelligenceExecutiveSnapshot {
  generated_at: string;
  period_days: number;
  narrative: string;
  kpis: FinanceIntelligenceKpis;
  scorecards: FinanceIntelligenceScorecard[];
  pl_bridge: FinanceIntelligencePLBridgeItem[];
  funnel_conversion: {
    project_to_quote_pct: number;
    quote_to_approved_pct: number;
    approved_to_win_pct: number;
  };
  top_segments: FinanceIntelligenceSegmentItem[];
  key_alerts: FinanceIntelligenceAlert[];
}

export interface FinanceIntelligenceExecutiveBriefSection {
  id: string;
  title: string;
  summary: string;
  highlights: string[];
}

export interface FinanceIntelligenceExecutiveBrief {
  generated_at: string;
  period_days: number;
  format: 'pdf-ready-brief';
  headline: string;
  sections: FinanceIntelligenceExecutiveBriefSection[];
  appendix: {
    scorecards: FinanceIntelligenceScorecard[];
    pl_bridge: FinanceIntelligencePLBridgeItem[];
    trend_tail: FinanceIntelligenceTrendPoint[];
    top_segments: FinanceIntelligenceSegmentItem[];
    key_alerts: FinanceIntelligenceAlert[];
  };
}

// Vendor Portal Types
export interface VendorBankProject {
  id: number;
  project_code?: string;
  name: string;
  customer_name: string;
  region?: string;
  rfp_deadline?: string;
  rfp_status?: string;
  card_volume_forecast_5y: number;
  transaction_volume_forecast_5y: number;
}

export interface VendorInvitation {
  id: number;
  project_id: number;
  supplier_id: number;
  status: 'pending' | 'sent' | 'viewed' | 'accepted' | 'declined' | 'responded';
  message?: string;
  sent_at?: string;
  viewed_at?: string;
  responded_at?: string;
  created_at?: string;
  bank_project?: VendorBankProject;
  rfp_draft?: {
    title?: string;
    cover_letter?: string;
    requirements_summary?: string;
    scope_of_work?: string;
    technical_requirements?: string;
    compliance_requirements?: string;
    pricing_requirements?: string;
    evaluation_criteria?: string;
    timeline?: string;
    terms_and_conditions?: string;
  } | null;
  vendor_project_id?: number | null;
}

export interface VendorBidStatus {
  invitations: {
    open: number;
    accepted: number;
    declined: number;
    total: number;
  };
  bids: {
    draft: number;
    submitted: number;
    won: number;
    lost: number;
    total: number;
  };
}
