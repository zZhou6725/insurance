import {
  CalendarOutlined,
  FileProtectOutlined,
  IdcardOutlined,
  SafetyCertificateOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { Button, Segmented, Skeleton } from 'antd';
import { useEffect, useState } from 'react';

import { SiteHeader } from './SiteHeader';
import { ApiError, getPolicy, listPolicies } from './api';
import { formatCategoryLabel } from './categoryLabels';
import {
  POLICY_STATUS_LABELS,
  formatDate,
  formatMoney,
  formatPeriod,
  plainText,
} from './formatters';
import { navigate } from './router';
import type { AuthSession, Policy } from './types';
import { BackButton, EmptyBlock, ErrorBlock, LoadingCards, StatusPill } from './ui';

interface ProtectedPageProps {
  session: AuthSession;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}

const POLICY_FILTERS = [
  { label: '全部', value: 'all' },
  { label: '生效中', value: 'active' },
  { label: '待生效', value: 'pending' },
  { label: '已过期', value: 'expired' },
  { label: '已取消', value: 'cancelled' },
];

const SNAPSHOT_LABELS: Record<string, string> = {
  category: '险种',
  annual_limit: '年度限额',
  deductible: '免赔额',
  coverage_amount: '保额',
  product_name: '产品名称',
  plan_name: '方案名称',
  payment_frequency: '缴费频率',
  premium_amount: '保费',
  type: '受益人类型',
  name: '姓名',
  relation: '与被保人关系',
  ratio: '受益比例',
  holder_name: '投保人',
  insured_name: '被保人',
  recommendation_reason: '推荐理由',
  occupancy: '职业',
};

export function policyStatusTone(status: string): 'success' | 'warning' | 'neutral' | 'danger' {
  if (status === 'active') return 'success';
  if (status === 'pending') return 'warning';
  if (status === 'cancelled') return 'danger';
  return 'neutral';
}

export function PolicyStatusPill({ status }: { status: string }) {
  return (
    <StatusPill tone={policyStatusTone(status)}>
      {POLICY_STATUS_LABELS[status] ?? status ?? '未知'}
    </StatusPill>
  );
}

export function PolicyCard({ policy }: { policy: Policy }) {
  const productName = policy.product?.name || '保险产品';
  const category = policy.product?.category;
  return (
    <article className="record-card policy-record-card">
      <div className="record-card__top">
        <div className="record-card__icon"><FileProtectOutlined /></div>
        <div className="record-card__title">
          <div>
            <h2>{productName}</h2>
            <span className="soft-badge">{formatCategoryLabel(category)}</span>
          </div>
          <p>保单号 <strong>{policy.policy_number}</strong></p>
        </div>
        <PolicyStatusPill status={policy.status} />
      </div>

      <dl className="record-facts">
        <div><dt><UserOutlined /> 被保人</dt><dd>{policy.insured_name || '未提供'}</dd></div>
        <div><dt><CalendarOutlined /> 保障期间</dt><dd>{formatPeriod(policy.effective_at, policy.expires_at)}</dd></div>
        <div><dt><SafetyCertificateOutlined /> 保额</dt><dd>{policy.coverage_amount ? `¥${formatMoney(policy.coverage_amount)}` : '以保单为准'}</dd></div>
        <div><dt>年缴保费</dt><dd>{policy.premium_amount ? `¥${formatMoney(policy.premium_amount, true)}` : '未提供'}</dd></div>
      </dl>

      <div className="record-card__footer">
        <span>投保人：{policy.holder_name || '未提供'}</span>
        <Button
          type="primary"
          ghost
          onClick={() => navigate(`/policies/${encodeURIComponent(policy.id)}`)}
        >
          查看保单详情
        </Button>
      </div>
    </article>
  );
}

export function PoliciesPage({
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ProtectedPageProps) {
  const [status, setStatus] = useState('all');
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    listPolicies(status)
      .then((response) => {
        if (!ignore) setPolicies(response.items ?? []);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(reason instanceof Error ? reason.message : '保单列表加载失败');
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [onSessionExpired, reloadKey, status]);

  const activeCount = policies.filter((policy) => policy.status === 'active').length;

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <section className="page-heading page-heading--split">
          <div>
            <span className="eyebrow">保单管理</span>
            <h1>我的保单</h1>
            <p>查看已生效的保障、被保人信息和保障期间；理赔时可从这里获取对应产品的理赔指引。</p>
          </div>
          {!loading && !error ? (
            <div className="heading-insight">
              <span>当前筛选</span>
              <strong>{policies.length} 份保单</strong>
              {status === 'all' && activeCount > 0 ? <small>其中 {activeCount} 份生效中</small> : null}
            </div>
          ) : null}
        </section>

        <div className="filter-row">
          <Segmented<string> options={POLICY_FILTERS} value={status} onChange={setStatus} />
          <Button icon={<FileProtectOutlined />} onClick={() => navigate('/claims')}>理赔服务</Button>
        </div>

        {loading ? (
          <LoadingCards count={3} />
        ) : error ? (
          <ErrorBlock
            title="保单暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : policies.length === 0 ? (
          <EmptyBlock
            title={status === 'all' ? '还没有保单' : '当前筛选下没有保单'}
            description={status === 'all' ? '完成方案项投保后，生成的保单会展示在这里。' : '可以切换到“全部”查看其他状态的保单。'}
            action={status === 'all'
              ? <Button type="primary" onClick={() => navigate('/plans')}>查看我的保障方案</Button>
              : <Button onClick={() => setStatus('all')}>查看全部保单</Button>}
          />
        ) : (
          <div className="record-list">
            {policies.map((policy) => <PolicyCard policy={policy} key={policy.id} />)}
          </div>
        )}
      </main>
      <footer className="site-footer">保单信息以保险公司最终出具的合同为准，本页面仅用于教学演示。</footer>
    </div>
  );
}

function snapshotRows(data: Record<string, unknown> | null | undefined): Array<[string, string]> {
  if (!data) return [];
  return Object.entries(data)
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => {
      if (key === 'category') return [SNAPSHOT_LABELS[key] ?? key, formatCategoryLabel(value)];
      if (['coverage_amount', 'premium_amount', 'annual_limit', 'deductible'].includes(key)) {
        return [SNAPSHOT_LABELS[key] ?? key, `¥${formatMoney(value)}`];
      }
      return [SNAPSHOT_LABELS[key] ?? key, plainText(value)];
    });
}

function SnapshotCard({ title, data }: { title: string; data?: Record<string, unknown> | null }) {
  const rows = snapshotRows(data);
  return (
    <section className="surface-card policy-info-card">
      <h2>{title}</h2>
      {rows.length ? (
        <dl className="info-list">
          {rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
      ) : (
        <p className="muted-text">暂无快照信息</p>
      )}
    </section>
  );
}

export function PolicyDetailPage({
  policyId,
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ProtectedPageProps & { policyId: string }) {
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    getPolicy(policyId)
      .then((data) => {
        if (!ignore) setPolicy(data);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(reason instanceof Error ? reason.message : '保单详情加载失败');
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [onSessionExpired, policyId, reloadKey]);

  const beneficiaryRows = snapshotRows(policy?.beneficiary);
  const productName = policy?.product?.name || '保险产品';

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <div className="page-back-row">
          <BackButton fallback="/policies" label="返回我的保单" />
        </div>

        {loading ? (
          <div className="surface-card detail-loading"><Skeleton active paragraph={{ rows: 10 }} /></div>
        ) : error ? (
          <ErrorBlock
            title="保单详情暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : !policy ? (
          <EmptyBlock
            title="没有找到这份保单"
            action={<Button onClick={() => navigate('/policies')}>返回我的保单</Button>}
          />
        ) : (
          <>
            <section className="policy-hero">
              <div className="policy-hero__main">
                <div className="policy-hero__icon"><SafetyCertificateOutlined /></div>
                <div>
                  <div className="heading-inline-tags">
                    <PolicyStatusPill status={policy.status} />
                    <span className="soft-badge">{formatCategoryLabel(policy.product?.category)}</span>
                  </div>
                  <h1>{productName}</h1>
                  <p>保单号 <strong>{policy.policy_number}</strong></p>
                </div>
              </div>
              <div className="button-row">
                <Button onClick={() => navigate(`/claims?policy_id=${encodeURIComponent(policy.id)}`)}>
                  查看理赔记录
                </Button>
                <Button
                  type="primary"
                  icon={<IdcardOutlined />}
                  onClick={() => navigate(`/claims/guide/${encodeURIComponent(policy.id)}`)}
                >
                  获取理赔指引
                </Button>
              </div>
            </section>

            <div className="policy-summary-grid">
              <div className="summary-box">
                <span>保障期间</span>
                <strong>{formatPeriod(policy.effective_at, policy.expires_at)}</strong>
              </div>
              <div className="summary-box">
                <span>基本保额</span>
                <strong>{policy.coverage_amount ? `¥${formatMoney(policy.coverage_amount)}` : '以保单为准'}</strong>
              </div>
              <div className="summary-box">
                <span>年缴保费</span>
                <strong>{policy.premium_amount ? `¥${formatMoney(policy.premium_amount, true)}` : '未提供'}</strong>
              </div>
              <div className="summary-box">
                <span>缴费频率</span>
                <strong>{policy.payment_frequency === 'annual' ? '年缴' : policy.payment_frequency || '未提供'}</strong>
              </div>
            </div>

            <div className="policy-detail-grid">
              <section className="surface-card policy-info-card">
                <h2>投保基本信息</h2>
                <dl className="info-list info-list--two">
                  <div><dt>保单号</dt><dd>{policy.policy_number}</dd></div>
                  <div><dt>投保申请号</dt><dd>{policy.application_no || '未提供'}</dd></div>
                  <div><dt>投保人</dt><dd>{policy.holder_name || '未提供'}</dd></div>
                  <div><dt>被保人</dt><dd>{policy.insured_name || '未提供'}</dd></div>
                  <div><dt>证件号（脱敏）</dt><dd>{policy.insured_id_no_masked || '未提供'}</dd></div>
                  <div><dt>联系电话</dt><dd>{policy.insured_phone || '未提供'}</dd></div>
                  <div><dt>生效日期</dt><dd>{formatDate(policy.effective_at)}</dd></div>
                  <div><dt>到期日期</dt><dd>{policy.expires_at ? formatDate(policy.expires_at) : '长期/未约定'}</dd></div>
                  <div><dt>承保出单时间</dt><dd>{policy.issued_at ? formatDate(policy.issued_at) : '未提供'}</dd></div>
                  <div><dt>支付完成时间</dt><dd>{policy.paid_at ? formatDate(policy.paid_at) : '未提供'}</dd></div>
                </dl>
              </section>

              <section className="surface-card policy-info-card">
                <h2>受益人信息</h2>
                {beneficiaryRows.length ? (
                  <dl className="info-list">
                    {beneficiaryRows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
                  </dl>
                ) : (
                  <p className="muted-text">暂未记录受益人信息，请以保险合同为准。</p>
                )}
              </section>

              <SnapshotCard title="保障责任快照" data={policy.coverage_snapshot} />
              <SnapshotCard title="投保方案快照" data={policy.policy_snapshot} />
            </div>

            <div className="policy-help-banner">
              <div>
                <strong>需要申请理赔？</strong>
                <p>先查看这份保单对应的理赔步骤、材料清单和注意事项。</p>
              </div>
              <Button
                type="primary"
                onClick={() => navigate(`/claims/guide/${encodeURIComponent(policy.id)}`)}
              >
                打开理赔指引
              </Button>
            </div>
          </>
        )}
      </main>
      <footer className="site-footer">保单信息以保险公司最终出具的合同为准，本页面仅用于教学演示。</footer>
    </div>
  );
}
