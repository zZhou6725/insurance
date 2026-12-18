import { readSession } from './auth';
import type {
  AuthSession,
  CalculatePremiumPayload,
  ChatHistory,
  ChatThread,
  Claim,
  ClaimGuide,
  CreateOrderPayload,
  InsuranceCategory,
  InsurancePlan,
  Order,
  PlanInterrupt,
  Policy,
  PremiumQuote,
  PricingSchemaResponse,
  Product,
  SavePlanPayload,
  UserSummary,
} from './types';

export const API_BASE = '/api/v1';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

interface RequestOptions {
  auth?: boolean;
}

function parseError(body: unknown, status: number): ApiError {
  if (body && typeof body === 'object') {
    const record = body as Record<string, unknown>;
    if (typeof record.message === 'string') {
      return new ApiError(record.message, status, typeof record.code === 'string' ? record.code : undefined);
    }
    if (typeof record.detail === 'string') {
      return new ApiError(record.detail, status, typeof record.code === 'string' ? record.code : undefined);
    }
    if (Array.isArray(record.detail)) {
      const details = record.detail
        .map((item) =>
          item && typeof item === 'object' && 'msg' in item
            ? String((item as { msg: unknown }).msg)
            : typeof item === 'string'
              ? item
              : '',
        )
        .filter(Boolean)
        .join('；');
      if (details) return new ApiError(details, status, typeof record.code === 'string' ? record.code : undefined);
    }
  }
  return new ApiError(status === 401 ? '登录状态已失效，请重新登录' : '请求失败，请稍后重试', status);
}

async function request<T>(path: string, init?: RequestInit, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers(init?.headers);
  if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  if (options.auth) {
    const token = readSession()?.accessToken;
    if (token) headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: 'include',
  });

  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw parseError(error, response.status);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function toQuery(params: Record<string, string | number | undefined | null>): string {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value));
  });
  const text = query.toString();
  return text ? `?${text}` : '';
}

/* ---------- 认证 ---------- */

interface AuthResponse {
  access_token: string;
  token_type?: string;
  user: UserSummary & { display_name?: string | null };
}

function normalizeSession(response: AuthResponse): AuthSession {
  return {
    accessToken: response.access_token,
    user: {
      ...response.user,
      displayName: response.user.displayName ?? response.user.display_name ?? response.user.username,
    },
  };
}

export async function loginUser(payload: { username: string; password: string }): Promise<AuthSession> {
  const response = await request<AuthResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return normalizeSession(response);
}

export async function registerUser(payload: {
  username: string;
  email: string;
  password: string;
}): Promise<AuthSession> {
  const response = await request<AuthResponse>('/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  return normalizeSession(response);
}

export async function refreshSession(): Promise<AuthSession> {
  const response = await request<AuthResponse>('/auth/refresh', { method: 'POST' }, { auth: true });
  return normalizeSession(response);
}

export async function logoutUser(): Promise<void> {
  await request<{ ok?: boolean }>('/auth/logout', { method: 'POST' }, { auth: true });
}

/* ---------- 产品与保费试算 ---------- */

export function listProducts(category: InsuranceCategory | 'all', signal?: AbortSignal): Promise<Product[]> {
  const params = new URLSearchParams();
  if (category !== 'all') params.set('category', category);
  const query = params.toString();
  return request<Product[]>(`/products${query ? `?${query}` : ''}`, { signal });
}

export function listProductsPage(
  category: InsuranceCategory | 'all',
  page: number,
  pageSize: number,
  signal?: AbortSignal,
): Promise<{ items: Product[]; total: number }> {
  const query = toQuery({
    category: category === 'all' ? undefined : category,
    page,
    page_size: pageSize,
  });
  return request<{ items: Product[]; total: number }>(`/products/page${query}`, { signal });
}

export function listCandidateProducts(params: {
  categories: string[];
  premium_min?: number;
  limit_per_category?: number;
}): Promise<Product[]> {
  const query = new URLSearchParams();
  params.categories.forEach((category) => query.append('categories', category));
  if (params.premium_min !== undefined) query.set('premium_min', String(params.premium_min));
  if (params.limit_per_category !== undefined) {
    query.set('limit_per_category', String(params.limit_per_category));
  }
  return request<Product[]>(`/products/candidates?${query.toString()}`);
}

export function getProduct(productId: number | string): Promise<Product> {
  return request<Product>(`/products/${encodeURIComponent(String(productId))}`);
}

export function getPricingSchema(productId: number | string): Promise<PricingSchemaResponse> {
  return request<PricingSchemaResponse>(
    `/products/${encodeURIComponent(String(productId))}/pricing-schema`,
  );
}

export function calculatePremium(payload: CalculatePremiumPayload): Promise<PremiumQuote> {
  return request<PremiumQuote>('/premium/calculate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/* ---------- 保险方案 ---------- */

export function listInsurancePlans(): Promise<{ items: InsurancePlan[] }> {
  return request<{ items: InsurancePlan[] }>('/insurance-plans', undefined, { auth: true });
}

export function getCurrentPlan(): Promise<InsurancePlan> {
  return request<InsurancePlan>('/insurance-plans/current', undefined, { auth: true });
}

export function getInsurancePlan(planId: string): Promise<InsurancePlan> {
  return request<InsurancePlan>(
    `/insurance-plans/${encodeURIComponent(planId)}`,
    undefined,
    { auth: true },
  );
}

export const getPlan = getInsurancePlan;

export function saveCurrentPlan(payload: SavePlanPayload): Promise<InsurancePlan> {
  return request<InsurancePlan>(
    '/insurance-plans/current',
    { method: 'PUT', body: JSON.stringify(payload) },
    { auth: true },
  );
}

export function markPlanItemInsured(planId: string, itemId: string): Promise<InsurancePlan> {
  return request<InsurancePlan>(
    `/insurance-plans/${encodeURIComponent(planId)}/items/${encodeURIComponent(itemId)}/insured`,
    { method: 'PATCH' },
    { auth: true },
  );
}

/* ---------- 保单 ---------- */

export function listPolicies(status: string = 'all'): Promise<{ items: Policy[] }> {
  return request<{ items: Policy[] }>(`/policies${toQuery({ status })}`, undefined, { auth: true });
}

export function getPolicy(policyId: string): Promise<Policy> {
  return request<Policy>(`/policies/${encodeURIComponent(policyId)}`, undefined, { auth: true });
}

/* ---------- 理赔 ---------- */

export function listClaims(params: { status?: string; policy_id?: string } = {}): Promise<{ items: Claim[] }> {
  return request<{ items: Claim[] }>(
    `/claims${toQuery({ status: params.status, policy_id: params.policy_id })}`,
    undefined,
    { auth: true },
  );
}

export function getClaim(claimId: string): Promise<Claim> {
  return request<Claim>(`/claims/${encodeURIComponent(claimId)}`, undefined, { auth: true });
}

export function getClaimGuide(policyId: string): Promise<ClaimGuide> {
  return request<ClaimGuide>(
    `/claim-guides/${encodeURIComponent(policyId)}`,
    undefined,
    { auth: true },
  );
}

export const CLAIM_APPLICATION_FORM_URL = `${API_BASE}/claim-guides/application-form`;

/* ---------- 订单 ---------- */

export function listOrders(): Promise<{ items: Order[] }> {
  return request<{ items: Order[] }>('/orders', undefined, { auth: true });
}

export function createOrder(payload: CreateOrderPayload): Promise<Order> {
  return request<Order>('/orders', { method: 'POST', body: JSON.stringify(payload) }, { auth: true });
}

export function getOrder(orderId: string): Promise<Order> {
  return request<Order>(`/orders/${encodeURIComponent(orderId)}`, undefined, { auth: true });
}

export function cancelOrder(orderId: string): Promise<Order> {
  return request<Order>(
    `/orders/${encodeURIComponent(orderId)}/cancel`,
    { method: 'POST' },
    { auth: true },
  );
}

/* ---------- 智能客服会话语义 ---------- */

export function listChatThreads(): Promise<ChatThread[]> {
  return request<ChatThread[]>('/chat-threads', undefined, { auth: true });
}

export function createChatThread(title = '保险咨询'): Promise<ChatThread> {
  return request<ChatThread>(
    '/chat-threads',
    { method: 'POST', body: JSON.stringify({ title }) },
    { auth: true },
  );
}

export function getChatHistory(threadId: string): Promise<ChatHistory> {
  return request<ChatHistory>(
    `/chat-threads/${encodeURIComponent(threadId)}/messages`,
    undefined,
    { auth: true },
  );
}

export function renameChatThread(threadId: string, title: string): Promise<ChatThread> {
  return request<ChatThread>(
    `/chat-threads/${encodeURIComponent(threadId)}`,
    { method: 'PATCH', body: JSON.stringify({ title }) },
    { auth: true },
  );
}

export async function deleteChatThread(threadId: string): Promise<void> {
  await request<void>(
    `/chat-threads/${encodeURIComponent(threadId)}`,
    { method: 'DELETE' },
    { auth: true },
  );
}

export async function streamChat(
  threadId: string,
  input: { message?: string; decision?: Record<string, unknown> },
  handlers: {
    onMessage: (chunk: string) => void;
    onAdditionalInfo?: (info: unknown) => void;
    onInterrupt?: (interrupt: PlanInterrupt) => void;
    onDone?: (payload: unknown) => void;
  },
): Promise<void> {
  const response = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(readSession()?.accessToken
        ? { Authorization: `Bearer ${readSession()!.accessToken}` }
        : {}),
    },
    body: JSON.stringify({ thread_id: threadId, ...input }),
  });
  if (!response.ok || !response.body) {
    const error = await response.json().catch(() => null);
    throw parseError(error, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? '';
    parts.forEach((eventText) => handleSseEvent(eventText, handlers));
  }
  buffer += decoder.decode();
  if (buffer.trim()) handleSseEvent(buffer, handlers);
}

function handleSseEvent(
  eventText: string,
  handlers: {
    onMessage: (chunk: string) => void;
    onAdditionalInfo?: (info: unknown) => void;
    onInterrupt?: (interrupt: PlanInterrupt) => void;
    onDone?: (payload: unknown) => void;
  },
) {
  const lines = eventText.split(/\r?\n/);
  const event = lines.find((line) => line.startsWith('event:'))?.slice(6).trim();
  const data = lines
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice(5).trimStart())
    .join('\n');
  if (!data) return;
  if (event === 'message') {
    handlers.onMessage(parseSseMessage(data));
    return;
  }
  if (event === 'interrupt') {
    const interrupt = parseInterrupt(data);
    if (interrupt) handlers.onInterrupt?.(interrupt);
    return;
  }
  if (event === 'additional_info') {
    handlers.onAdditionalInfo?.(parseJsonLike(data) ?? data);
    return;
  }
  if (event === 'done') {
    handlers.onDone?.(parseJsonLike(data) ?? data);
  }
}

function parseSseMessage(data: string): string {
  try {
    const value = JSON.parse(data) as unknown;
    return typeof value === 'string' ? value : JSON.stringify(value);
  } catch {
    return data;
  }
}

function parseInterrupt(data: string): PlanInterrupt | null {
  const parsed = parseJsonLike(data);
  const value = Array.isArray(parsed) ? parsed[0] : parsed;
  if (!value || typeof value !== 'object') return null;
  const candidate = value as Partial<PlanInterrupt>;
  if (!('plan' in candidate) || typeof candidate.confirm_info !== 'string') return null;
  return {
    plan: candidate.plan,
    confirm_info: candidate.confirm_info,
    action: Array.isArray(candidate.action)
      ? candidate.action.filter(
          (item): item is 'approve' | 'reject' => item === 'approve' || item === 'reject',
        )
      : ['approve', 'reject'],
  };
}

function parseJsonLike(data: string): unknown {
  try {
    return JSON.parse(data);
  } catch {
    return null;
  }
}
