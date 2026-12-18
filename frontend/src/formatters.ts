export function formatMoney(value: unknown, withDecimals = false): string {
  if (value === null || value === undefined || value === '') return '—';
  const amount = Number(value);
  if (!Number.isFinite(amount)) return String(value);
  return amount.toLocaleString('zh-CN', {
    minimumFractionDigits: withDecimals ? 2 : 0,
    maximumFractionDigits: 2,
  });
}

export function formatDate(value: unknown): string {
  if (!value) return '—';
  const date = new Date(String(value));
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}

export function formatDateTime(value: unknown): string {
  if (!value) return '—';
  const date = new Date(String(value));
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date);
}

export function formatPeriod(start: unknown, end: unknown): string {
  if (!start && !end) return '—';
  if (start && end) return `${formatDate(start)} 至 ${formatDate(end)}`;
  return start ? `${formatDate(start)} 起` : `至 ${formatDate(end)}`;
}

export const PLAN_STATUS_LABELS: Record<string, string> = {
  uninsured: '未投保',
  applying: '部分已投保',
  insured: '已全部投保',
};

export const PLAN_ITEM_STATUS_LABELS: Record<string, string> = {
  uninsured: '未投保',
  insured: '已投保',
};

export const POLICY_STATUS_LABELS: Record<string, string> = {
  active: '生效中',
  pending: '待生效',
  expired: '已过期',
  cancelled: '已取消',
  terminated: '已终止',
};

export const CLAIM_STATUS_LABELS: Record<string, string> = {
  submitted: '已提交',
  reviewing: '审核中',
  approved: '已通过',
  rejected: '已拒赔',
  paid: '已支付',
};

export const ORDER_STATUS_LABELS: Record<string, string> = {
  pending_payment: '待支付',
  pending_policy: '待出单',
  paid: '已支付',
  completed: '已完成',
  cancelled: '已取消',
};

export function plainText(value: unknown): string {
  if (value === null || value === undefined || value === '') return '未提供';
  if (Array.isArray(value)) return value.map((item) => plainText(item)).join('、');
  if (typeof value === 'object') {
    return Object.entries(value as Record<string, unknown>)
      .map(([key, item]) => `${key}：${plainText(item)}`)
      .join('；');
  }
  return String(value);
}
