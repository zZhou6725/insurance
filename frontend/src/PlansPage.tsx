import {
  ArrowRightOutlined,
  BulbOutlined,
  CalendarOutlined,
  FileTextOutlined,
  PlusOutlined,
  SafetyCertificateOutlined,
  WalletOutlined,
} from '@ant-design/icons';
import { Alert, Button, Skeleton } from 'antd';
import { useEffect, useState } from 'react';

import { SiteHeader } from './SiteHeader';
import { ApiError, getInsurancePlan, listInsurancePlans } from './api';
import { CATEGORY_LABELS, formatCategoryLabel } from './categoryLabels';
import {
  PLAN_ITEM_STATUS_LABELS,
  PLAN_STATUS_LABELS,
  formatDateTime,
  formatMoney,
  plainText,
} from './formatters';
import { navigate } from './router';
import type { AuthSession, InsurancePlan, InsurancePlanItem } from './types';
import { BackButton, EmptyBlock, ErrorBlock, LoadingCards, StatusPill } from './ui';

interface ProtectedPageProps {
  session: AuthSession;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}

const PROFILE_LABELS: Record<string, string> = {
  name: '姓名',
  age: '年龄',
  gender: '性别',
  occupation: '职业',
  budget: '年预算',
  social_security: '社保情况',
  city: '所在城市',
};

function planTone(status: string): 'success' | 'warning' | 'neutral' {
  if (status === 'insured') return 'success';
  if (status === 'applying') return 'warning';
  return 'neutral';
}

function PlanStatusPill({ status }: { status: string }) {
  return (
    <StatusPill tone={planTone(status)}>
      {PLAN_STATUS_LABELS[status] ?? status}
    </StatusPill>
  );
}

function errorMessage(reason: unknown, fallback: string): string {
  return reason instanceof Error ? reason.message : fallback;
}

function PlanCard({ plan }: { plan: InsurancePlan }) {
  return (
    <article className="plan-list-card">
      <div className="plan-list-card__header">
        <div>
          <div className="plan-list-card__badges">
            <span className="soft-badge">{plan.version ? `版本 v${plan.version}` : '已保存方案'}</span>
            <PlanStatusPill status={plan.status} />
          </div>
          <h2>{plan.plan_name}</h2>
          {plan.summary ? <p>{plan.summary}</p> : <p className="muted-text">暂无方案摘要</p>}
        </div>
        <div className="plan-list-card__budget">
          <span>年缴预算</span>
          <strong>
            {plan.annual_premium_budget === null || plan.annual_premium_budget === undefined
              ? '待确定'
              : `¥${formatMoney(plan.annual_premium_budget)}`}
          </strong>
        </div>
      </div>

      {plan.budget_note ? (
        <p className="plan-list-card__note"><BulbOutlined />{plan.budget_note}</p>
      ) : null}

      {plan.items?.length ? (
        <div className="plan-list-card__items">
          {plan.items.slice(0, 4).map((item) => (
            <span key={item.id}>
              {item.product?.name || `产品 #${item.product_id}`}
              <em>{CATEGORY_LABELS[item.category ?? item.product?.category ?? ''] ?? '保险产品'}</em>
            </span>
          ))}
          {plan.items.length > 4 ? <small>另有 {plan.items.length - 4} 项</small> : null}
        </div>
      ) : null}

      <div className="plan-list-card__footer">
        <span><CalendarOutlined />更新于 {formatDateTime(plan.updated_at)}</span>
        <Button
          type="primary"
          icon={<ArrowRightOutlined />}
          onClick={() => navigate(`/plans/${plan.id}`)}
        >
          查看方案
        </Button>
      </div>
    </article>
  );
}

export function PlansPage({
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ProtectedPageProps) {
  const [plans, setPlans] = useState<InsurancePlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    listInsurancePlans()
      .then((response) => {
        if (!ignore) setPlans(response.items ?? []);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onSessionExpired();
        } else {
          setError(errorMessage(reason, '保障方案加载失败'));
        }
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [onSessionExpired, reloadKey]);

  const totalBudget = plans.reduce((sum, plan) => {
    const value = Number(plan.annual_premium_budget);
    return Number.isFinite(value) ? sum + value : sum;
  }, 0);

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <section className="page-heading page-heading--split">
          <div>
            <span className="eyebrow">保险方案</span>
            <h1>我的保障方案</h1>
            <p>查看智能顾问为你整理并确认保存的方案，按方案项继续完成投保。</p>
          </div>
          <Button
            type="primary"
            size="large"
            icon={<PlusOutlined />}
            onClick={() => navigate('/advisor')}
          >
            让顾问为我规划
          </Button>
        </section>

        {!loading && !error && plans.length > 0 ? (
          <div className="metric-strip">
            <div><span>已保存方案</span><strong>{plans.length}</strong><small>份</small></div>
            <div>
              <span>方案预算合计</span>
              <strong>¥{formatMoney(totalBudget)}</strong>
              <small>/ 年</small>
            </div>
            <div><span>方案调整</span><strong className="metric-strip__text">随时找顾问</strong></div>
          </div>
        ) : null}

        {loading ? (
          <LoadingCards count={3} />
        ) : error ? (
          <ErrorBlock
            title="保障方案暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : plans.length === 0 ? (
          <EmptyBlock
            title="还没有保存的保障方案"
            description="告诉智能顾问你的年龄、职业、预算和保障需求，确认后即可在这里查看。"
            action={<Button type="primary" icon={<PlusOutlined />} onClick={() => navigate('/advisor')}>去咨询智能顾问</Button>}
          />
        ) : (
          <div className="plan-list">
            {plans.map((plan) => <PlanCard plan={plan} key={plan.id} />)}
          </div>
        )}
      </main>
      <footer className="site-footer">方案中的预算和推荐理由仅供参考，实际承保与保费以保险公司结果为准。</footer>
    </div>
  );
}

function profileItems(profile: Record<string, unknown> | null | undefined): Array<[string, string]> {
  if (!profile) return [];
  return Object.entries(profile)
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => [PROFILE_LABELS[key] ?? key, plainText(value)]);
}

function itemTone(status: string): 'success' | 'neutral' {
  return status === 'insured' ? 'success' : 'neutral';
}

function applyToItem(item: InsurancePlanItem) {
  const params = new URLSearchParams({
    plan_id: item.plan_id,
    item_id: item.id,
    product_id: String(item.product_id),
  });
  navigate(`/apply?${params.toString()}`);
}

export function PlanDetailPage({
  planId,
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ProtectedPageProps & { planId: string }) {
  const [plan, setPlan] = useState<InsurancePlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    getInsurancePlan(planId)
      .then((data) => {
        if (!ignore) setPlan(data);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(errorMessage(reason, '方案详情加载失败'));
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [onSessionExpired, planId, reloadKey]);

  const profile = profileItems(plan?.insured_profile);
  const items = plan?.items ?? [];
  const insuredCount = items.filter((item) => item.status === 'insured').length;

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <div className="page-back-row">
          <BackButton fallback="/plans" label="返回方案中心" />
        </div>

        {loading ? (
          <div className="surface-card detail-loading"><Skeleton active paragraph={{ rows: 10 }} /></div>
        ) : error ? (
          <ErrorBlock
            title="方案详情暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : !plan ? (
          <EmptyBlock
            title="没有找到这份方案"
            action={<Button onClick={() => navigate('/plans')}>返回方案中心</Button>}
          />
        ) : (
          <>
            <section className="page-heading page-heading--split">
              <div>
                <div className="heading-inline-tags">
                  <PlanStatusPill status={plan.status} />
                  <span className="soft-badge">版本 v{plan.version ?? 1}</span>
                </div>
                <h1>{plan.plan_name}</h1>
                <p>{plan.summary || '暂无方案摘要'}</p>
              </div>
              <div className="button-row">
                <Button onClick={() => navigate('/advisor')}>找顾问调整方案</Button>
              </div>
            </section>

            <div className="plan-overview-grid">
              <section className="surface-card plan-overview-card">
                <div className="overview-budget">
                  <span>年度保费预算</span>
                  <strong>
                    ¥{formatMoney(plan.annual_premium_budget ?? 0)}
                    <small> / 年</small>
                  </strong>
                  <p><WalletOutlined /> {plan.budget_note || '预算为年缴参考，不代表真实报价。'}</p>
                </div>
                <dl className="overview-stats">
                  <div><dt>方案项</dt><dd>{items.length}</dd></div>
                  <div><dt>已投保</dt><dd>{insuredCount}</dd></div>
                  <div><dt>最近更新</dt><dd>{formatDateTime(plan.updated_at)}</dd></div>
                </dl>
              </section>

              <section className="surface-card profile-card">
                <div className="card-heading">
                  <div>
                    <span className="eyebrow">被保人画像</span>
                    <h2>方案依据</h2>
                  </div>
                  <FileTextOutlined />
                </div>
                {profile.length ? (
                  <dl className="profile-list">
                    {profile.map(([label, value]) => (
                      <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
                    ))}
                  </dl>
                ) : (
                  <p className="muted-text">这份方案还没有填写被保人画像。</p>
                )}
              </section>
            </div>

            <section className="plan-items-section">
              <div className="section-title-row">
                <div>
                  <span className="eyebrow">方案明细</span>
                  <h2>推荐产品与投保进度</h2>
                </div>
                <span className="muted-text">按优先级排列</span>
              </div>

              {items.length === 0 ? (
                <EmptyBlock
                  title="方案中暂无方案项"
                  description="可以返回智能顾问，补充需求后重新生成方案。"
                  action={<Button onClick={() => navigate('/advisor')}>咨询顾问</Button>}
                />
              ) : (
                <div className="plan-detail-list">
                  {[...items]
                    .sort((left, right) => left.priority - right.priority)
                    .map((item) => {
                      const productName = item.product?.name || `保险产品 #${item.product_id}`;
                      const category = item.category ?? item.product?.category ?? '';
                      return (
                        <article className="surface-card plan-detail-item" key={item.id}>
                          <div className="plan-detail-item__index">
                            <span>优先级</span>
                            <strong>{String(item.priority).padStart(2, '0')}</strong>
                          </div>
                          <div className="plan-detail-item__body">
                            <div className="plan-detail-item__title">
                              <div>
                                <h3>{productName}</h3>
                                <span className="soft-badge">{formatCategoryLabel(category)}</span>
                              </div>
                              <StatusPill tone={itemTone(item.status)}>
                                {PLAN_ITEM_STATUS_LABELS[item.status] ?? item.status}
                              </StatusPill>
                            </div>
                            <dl className="plan-detail-item__meta">
                              <div>
                                <dt>年缴预算</dt>
                                <dd>
                                  {item.annual_premium_budget === null || item.annual_premium_budget === undefined
                                    ? '待确定'
                                    : `¥${formatMoney(item.annual_premium_budget)} / 年`}
                                </dd>
                              </div>
                              <div>
                                <dt>产品编号</dt>
                                <dd>#{item.product_id}</dd>
                              </div>
                            </dl>
                            {item.recommendation_reason ? (
                              <p className="plan-detail-item__reason">
                                <BulbOutlined />{item.recommendation_reason}
                              </p>
                            ) : null}
                          </div>
                          <div className="plan-detail-item__actions">
                            <Button onClick={() => navigate(`/products/${item.product_id}`)}>查看产品</Button>
                            {item.status === 'insured' ? (
                              <Button type="primary" ghost icon={<SafetyCertificateOutlined />} onClick={() => navigate('/policies')}>
                                查看保单
                              </Button>
                            ) : (
                              <Button type="primary" icon={<ArrowRightOutlined />} onClick={() => applyToItem(item)}>
                                去投保
                              </Button>
                            )}
                          </div>
                        </article>
                      );
                    })}
                </div>
              )}
            </section>

            <Alert
              className="page-footnote-alert"
              type="info"
              showIcon
              message="方案保存不等于投保完成"
              description="只有逐项完成投保流程并生成保单后，方案项才会变为“已投保”。"
            />
          </>
        )}
      </main>
      <footer className="site-footer">方案内容由智能顾问根据你提供的信息生成，请结合合同条款独立判断。</footer>
    </div>
  );
}
