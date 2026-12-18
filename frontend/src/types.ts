export type InsuranceCategory = 'medical' | 'critical_illness' | 'life' | 'accident';

export interface Product {
  id: number;
  name: string;
  clause_name: string;
  category: InsuranceCategory;
  insurer: string;
  image_url: string | null;
  description: string | null;
  min_premium: number | string | null;
  max_premium: number | string | null;
  target_group: string | null;
  highlights: string[];
  status: string;
}

export interface UserSummary {
  id: number;
  username: string;
  email: string;
  displayName: string | null;
}

export interface AuthSession {
  accessToken: string;
  user: UserSummary;
}

export interface ChatThread {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  additionalInfo?: AdditionalInfo[];
  additional_info?: unknown;
}

export interface ChatHistory {
  thread_id: string;
  messages: ChatMessage[];
  interrupt: PlanInterrupt | null;
  additional_info?: unknown;
}

export interface PlanInterrupt {
  plan: unknown;
  confirm_info: string;
  action: Array<'approve' | 'reject'>;
}

export interface ClauseSource {
  source_id: string;
  clause_name?: string | null;
  document_name?: string | null;
  section_path?: string | string[] | null;
  clause_no?: string | null;
  content?: string | null;
  score?: number | null;
  [key: string]: unknown;
}

export interface AdditionalProduct {
  id?: number | string;
  plan_id?: string | null;
  product_id?: number | string;
  name?: string;
  product_name?: string;
  category?: string;
  image_url?: string | null;
  description?: string | null;
  min_premium?: number | string | null;
  annual_premium_budget?: number | string | null;
  target_group?: string | null;
  highlights?: string[];
  recommendation_reason?: string | null;
  reason?: string | null;
  status?: string | null;
  [key: string]: unknown;
}

export interface AdditionalPolicy {
  id?: string;
  policy_number?: string | null;
  application_no?: string | null;
  status?: string | null;
  effective_at?: string | null;
  expires_at?: string | null;
  holder_name?: string | null;
  insured_name?: string | null;
  insured_id_no_masked?: string | null;
  insured_phone?: string | null;
  coverage_amount?: number | string | null;
  premium_amount?: number | string | null;
  payment_frequency?: string | null;
  product_id?: number | string;
  product?: AdditionalProduct;
  coverage_snapshot?: Record<string, unknown> | null;
  policy_snapshot?: Record<string, unknown> | null;
  [key: string]: unknown;
}

export type AdditionalInfo =
  | { type: 'clause_sources'; sources: ClauseSource[] }
  | { type: 'products'; title: string; products: AdditionalProduct[] }
  | { type: 'policies'; title: string; policies: AdditionalPolicy[] };

/* ---------- 产品与保费试算 ---------- */

export interface PricingFieldOption {
  value: string | number;
  label: string;
  description?: string;
}

export type PricingOption = string | number | PricingFieldOption;

export interface PricingField {
  key: string;
  label: string;
  type: 'plan_select' | 'select' | 'integer' | 'number' | 'money' | string;
  required?: boolean;
  min?: number;
  max?: number;
  options?: PricingOption[];
  options_ref?: string;
  description?: string;
}

export interface PricingSchemaDefinition {
  title?: string;
  fields: PricingField[];
  plan_options?: PricingFieldOption[];
  rules?: unknown[];
}

export interface PricingSchemaResponse {
  product_id: number;
  scenario: string;
  schema_version: string;
  schema: PricingSchemaDefinition;
}

export interface PremiumBreakdownItem {
  item: string;
  name: string;
  premium: string;
  source?: Record<string, unknown>;
}

export interface PremiumQuote {
  quote_id: string;
  product_id: number;
  plan_code: string;
  pricing_mode: string;
  annual_premium: string;
  payment_frequency: string;
  breakdown: PremiumBreakdownItem[];
  warnings: string[];
  expires_at: string;
}

export interface CalculatePremiumPayload {
  product_id: number;
  scenario?: string;
  answers: Record<string, unknown>;
}

/* ---------- 保险方案 ---------- */

export type PlanStatus = 'uninsured' | 'applying' | 'insured';
export type PlanItemStatus = 'uninsured' | 'insured';

export interface PlanProductSummary {
  id?: number;
  name?: string;
  category?: string;
  image_url?: string | null;
  insurer?: string;
  [key: string]: unknown;
}

export interface InsurancePlanItem {
  id: string;
  plan_id: string;
  product_id: number;
  category?: string | null;
  priority: number;
  recommendation_reason?: string | null;
  annual_premium_budget?: number | string | null;
  status: PlanItemStatus;
  product?: PlanProductSummary | null;
  created_at?: string;
  updated_at?: string;
}

export interface InsurancePlan {
  id: string;
  user_id: number;
  plan_name: string;
  summary?: string | null;
  budget_note?: string | null;
  insured_profile?: Record<string, unknown> | null;
  status: PlanStatus;
  annual_premium_budget?: number | string | null;
  version?: number;
  created_at?: string;
  updated_at?: string;
  items: InsurancePlanItem[];
}

export interface SavePlanItemPayload {
  product_id: number;
  category: string;
  priority?: number;
  recommendation_reason?: string;
  annual_premium_budget?: number | string;
}

export interface SavePlanPayload {
  plan_name: string;
  summary?: string;
  budget_note?: string;
  insured_profile?: Record<string, unknown>;
  items: SavePlanItemPayload[];
}

/* ---------- 保单 ---------- */

export interface PolicyProductSummary {
  id?: number;
  name?: string;
  category?: string;
  image_url?: string | null;
  insurer?: string;
  [key: string]: unknown;
}

export interface Policy {
  id: string;
  user_id: number;
  product_id: number;
  policy_number: string;
  application_no?: string | null;
  status: 'pending' | 'active' | 'expired' | 'cancelled' | 'terminated' | string;
  effective_at?: string | null;
  expires_at?: string | null;
  holder_name?: string | null;
  insured_name?: string | null;
  insured_id_no_masked?: string | null;
  insured_phone?: string | null;
  coverage_amount?: number | string | null;
  premium_amount?: number | string | null;
  payment_frequency?: string | null;
  beneficiary?: Record<string, unknown> | null;
  policy_snapshot?: Record<string, unknown> | null;
  coverage_snapshot?: Record<string, unknown> | null;
  product?: PolicyProductSummary | null;
  paid_at?: string | null;
  issued_at?: string | null;
  created_at?: string;
  updated_at?: string;
}

/* ---------- 理赔 ---------- */

export interface ClaimPolicySummary {
  id?: string;
  policy_number?: string | null;
  product_id?: number;
  product_name?: string;
  [key: string]: unknown;
}

export interface Claim {
  id: string;
  user_id?: number;
  policy_id: string;
  claim_number: string;
  claim_type: string;
  amount?: number | string | null;
  description?: string | null;
  status: 'submitted' | 'reviewing' | 'approved' | 'rejected' | 'paid' | string;
  status_message?: string | null;
  policy?: ClaimPolicySummary | null;
  submitted_at?: string | null;
  updated_at?: string | null;
}

export interface ClaimGuideStep {
  title: string;
  description: string;
}

export interface ClaimGuideMaterial {
  name: string;
  required: boolean;
  remark?: string | null;
}

export interface ClaimGuide {
  policy_id: string;
  product_id: number;
  product_name: string;
  download_uri: string;
  steps: ClaimGuideStep[];
  materials: ClaimGuideMaterial[];
  notes: string[];
}

/* ---------- 订单 ---------- */

export interface OrderItem {
  quote_id: string;
  product_id: number;
  product_name?: string | null;
  annual_premium?: string | null;
}

export interface Order {
  id: string;
  user_id?: number;
  thread_id?: string | null;
  order_number: string;
  confirmation_id?: string | null;
  idempotency_key?: string | null;
  items: OrderItem[];
  quote_ids?: string[];
  total_premium: string | number;
  recommendation_snapshot?: Record<string, unknown> | null;
  status: 'pending_payment' | 'pending_policy' | 'paid' | 'completed' | 'cancelled' | string;
  created_at?: string;
  updated_at?: string;
}

export interface CreateOrderPayload {
  quote_ids?: string[];
  idempotency_key?: string;
  thread_id?: string;
  confirmation_id?: string;
  items?: Array<{ quote_id: string; product_id: number }>;
  recommendation_snapshot?: Record<string, unknown>;
}
