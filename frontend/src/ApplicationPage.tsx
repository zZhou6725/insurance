import {
  ArrowLeftOutlined,
  CheckCircleOutlined,
  FileTextOutlined,
  HeartOutlined,
  IdcardOutlined,
  PayCircleOutlined,
  SafetyCertificateOutlined,
  WalletOutlined,
} from '@ant-design/icons';
import { Alert, Button, Checkbox, Skeleton, Steps } from 'antd';
import { useEffect, useState } from 'react';

import { SiteHeader } from './SiteHeader';
import { ApiError, getInsurancePlan, getProduct, markPlanItemInsured } from './api';
import { formatCategoryLabel } from './categoryLabels';
import { formatMoney } from './formatters';
import { navigate } from './router';
import type { AuthSession, InsurancePlan, InsurancePlanItem, Product } from './types';

interface ApplicationPageProps {
  session: AuthSession;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}

const APPLICATION_STEPS = [
  { title: '保费试算', icon: <PayCircleOutlined /> },
  { title: '客户告知', icon: <FileTextOutlined /> },
  { title: '健康告知', icon: <HeartOutlined /> },
  { title: '保单信息', icon: <IdcardOutlined /> },
  { title: '确认投保', icon: <CheckCircleOutlined /> },
];

export function ApplicationPage({
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ApplicationPageProps) {
  const params = new URLSearchParams(window.location.search);
  const productIdParam = params.get('product_id');
  const planId = params.get('plan_id');
  const itemId = params.get('item_id');

  const [currentStep, setCurrentStep] = useState(0);
  const [plan, setPlan] = useState<InsurancePlan | null>(null);
  const [item, setItem] = useState<InsurancePlanItem | null>(null);
  const [product, setProduct] = useState<Product | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [acknowledged, setAcknowledged] = useState<Record<number, boolean>>({});
  const [submitting, setSubmitting] = useState(false);
  const [paid, setPaid] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      setLoading(true);
      setError(null);
      setLoadError(null);
      if (!planId || !itemId) {
        setLoadError('缺少方案项信息，请从“我的保障方案”进入投保流程。');
        setLoading(false);
        return;
      }
      try {
        const loadedPlan = await getInsurancePlan(planId);
        if (ignore) return;
        setPlan(loadedPlan);
        const loadedItem = loadedPlan.items?.find((entry) => entry.id === itemId) ?? null;
        if (!loadedItem) {
          setLoadError('在这份方案中没有找到对应的方案项，可能已被调整。');
          setLoading(false);
          return;
        }
        setItem(loadedItem);
        const resolvedProductId = loadedItem.product_id ?? Number(productIdParam);
        if (resolvedProductId) {
          try {
            const loadedProduct = await getProduct(resolvedProductId);
            if (!ignore) setProduct(loadedProduct);
          } catch {
            // 产品信息失败不阻断方案项投保，页面仍会展示方案项基本字段。
          }
        }
      } catch (reason) {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onSessionExpired();
          return;
        }
        setLoadError(reason instanceof Error ? reason.message : '投保信息加载失败');
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    void load();
    return () => {
      ignore = true;
    };
  }, [itemId, onSessionExpired, planId, productIdParam]);

  async function pay() {
    if (!planId || !itemId || submitting || paid) return;
    setSubmitting(true);
    setError(null);
    try {
      const updatedPlan = await markPlanItemInsured(planId, itemId);
      setPlan(updatedPlan);
      setItem(updatedPlan.items?.find((entry) => entry.id === itemId) ?? item);
      setPaid(true);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        onSessionExpired();
        return;
      }
      setError(reason instanceof Error ? reason.message : '投保提交失败，请稍后重试');
    } finally {
      setSubmitting(false);
    }
  }

  const isLastStep = currentStep === APPLICATION_STEPS.length - 1;
  const needsAck = currentStep === 1 || currentStep === 2 || currentStep === 4;
  const canContinue = !needsAck || Boolean(acknowledged[currentStep]);
  const productName = product?.name || item?.product?.name || (item ? `保险产品 #${item.product_id}` : '未选择产品');
  const category = item?.category ?? product?.category ?? item?.product?.category;
  const currentBudget = item?.annual_premium_budget;

  return (
    <div className="page-shell application-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main application-main">
        <div className="page-back-row">
          <Button
            type="text"
            className="back-button"
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate(planId ? `/plans/${encodeURIComponent(planId)}` : '/plans')}
          >
            返回我的保障方案
          </Button>
        </div>

        {loading ? (
          <div className="surface-card detail-loading"><Skeleton active paragraph={{ rows: 10 }} /></div>
        ) : loadError ? (
          <Alert
            showIcon
            type="warning"
            message="投保信息不完整"
            description={loadError}
            action={<Button size="small" onClick={() => navigate('/plans')}>返回方案中心</Button>}
          />
        ) : (
          <>
            <section className="application-header application-header--split">
              <div>
                <span>投保流程 · {plan?.plan_name || '保障方案'}</span>
                <h1>{productName}</h1>
                <p>
                  {formatCategoryLabel(category)}
                  {item?.annual_premium_budget !== null && item?.annual_premium_budget !== undefined
                    ? ` · 年缴预算参考 ¥${formatMoney(item.annual_premium_budget)}`
                    : ''}
                </p>
              </div>
              <div className="application-header__side">
                {product?.image_url ? (
                  <img src={product.image_url} alt="" referrerPolicy="no-referrer" />
                ) : (
                  <span className="application-header__fallback"><SafetyCertificateOutlined /></span>
                )}
                <div>
                  <span>当前进度</span>
                  <strong>{paid ? '投保完成' : `第 ${currentStep + 1} / ${APPLICATION_STEPS.length} 步`}</strong>
                </div>
              </div>
            </section>

            <section className="application-flow">
              <Steps
                current={paid ? APPLICATION_STEPS.length : currentStep}
                items={APPLICATION_STEPS.map((step) => ({ title: step.title, icon: step.icon }))}
              />

              {error ? <Alert showIcon type="error" message="提交失败" description={error} /> : null}

              {paid ? (
                <div className="application-success">
                  <div className="application-success__icon"><CheckCircleOutlined /></div>
                  <span className="eyebrow">教学演示流程已完成</span>
                  <h2>方案项已标记为“已投保”</h2>
                  <p>后端已同步生成教学保单数据。你可以在“我的保单”里查看这份保障，并从保单获取理赔指引。</p>
                  <div className="application-success__actions">
                    <Button type="primary" size="large" icon={<SafetyCertificateOutlined />} onClick={() => navigate('/policies')}>
                      查看我的保单
                    </Button>
                    <Button size="large" onClick={() => navigate(planId ? `/plans/${encodeURIComponent(planId)}` : '/plans')}>
                      返回我的方案
                    </Button>
                  </div>
                  <Alert
                    className="application-success__note"
                    type="info"
                    showIcon
                    message="本流程仅验证投保演示闭环"
                    description="页面没有收集真实客户告知、健康告知或支付信息，也不会向任何保险公司发起真实投保。"
                  />
                </div>
              ) : (
                <div className="application-step-body">
                  <span className="eyebrow">步骤 {String(currentStep + 1).padStart(2, '0')}</span>
                  <h2>{APPLICATION_STEPS[currentStep].title}</h2>

                  {currentStep === 0 ? (
                    <>
                      <p>这是针对方案项“{productName}”的预算参考。需要更精确的金额时，可以打开该产品的试算页面，按保障条件填写测算。</p>
                      <div className="application-info-grid">
                        <div>
                          <span>方案项年缴预算参考</span>
                          <strong>{currentBudget !== null && currentBudget !== undefined ? `¥${formatMoney(currentBudget)} / 年` : '未设置预算'}</strong>
                        </div>
                        <div>
                          <span>方案总预算</span>
                          <strong>{plan?.annual_premium_budget ? `¥${formatMoney(plan.annual_premium_budget)} / 年` : '未设置预算'}</strong>
                        </div>
                        <div>
                          <span>方案状态</span>
                          <strong>{plan?.status === 'insured' ? '已全部投保' : plan?.status === 'applying' ? '部分已投保' : '未投保'}</strong>
                        </div>
                      </div>
                      <div className="button-row">
                        <Button
                          icon={<PayCircleOutlined />}
                          onClick={() => {
                            if (item) navigate(`/products/${item.product_id}/quote`);
                          }}
                        >
                          打开保费试算
                        </Button>
                      </div>
                    </>
                  ) : null}

                  {currentStep === 1 ? (
                    <>
                      <p>请确认已经了解产品的基本情况、主条款和保障责任。投保前应以保险合同和保险公司正式说明为准。</p>
                      <ul className="application-notice-list">
                        <li>重点核对保障期间、保险责任、责任免除、等待期和免赔约定。</li>
                        <li>确认投保人、被保人和受益人的信息与实际关系一致。</li>
                        <li>本页面为教学演示，不构成保险公司的承保承诺。</li>
                      </ul>
                      <Checkbox
                        checked={Boolean(acknowledged[1])}
                        onChange={(event) => setAcknowledged((current) => ({ ...current, 1: event.target.checked }))}
                      >
                        我已了解以上客户告知内容
                      </Checkbox>
                    </>
                  ) : null}

                  {currentStep === 2 ? (
                    <>
                      <Alert
                        type="warning"
                        showIcon
                        message="健康告知必须以保险公司的正式问卷为准"
                        description="本页面不会收集或提交健康信息。实际投保时，请按保险公司要求如实告知，避免影响后续理赔。"
                      />
                      <p>继续后续步骤前，请确认你了解：健康告知属于正式投保的重要环节，本演示流程不代替保险公司的核保。</p>
                      <Checkbox
                        checked={Boolean(acknowledged[2])}
                        onChange={(event) => setAcknowledged((current) => ({ ...current, 2: event.target.checked }))}
                      >
                        我已了解健康告知要求，正式投保时会如实填写
                      </Checkbox>
                    </>
                  ) : null}

                  {currentStep === 3 ? (
                    <>
                      <p>以下信息来自当前方案项和产品资料。正式保单信息以保险公司承保后出具的合同为准。</p>
                      <div className="application-info-grid">
                        <div><span>保险产品</span><strong>{productName}</strong></div>
                        <div><span>保险类型</span><strong>{formatCategoryLabel(category)}</strong></div>
                        <div><span>承保公司</span><strong>{product?.insurer || item?.product?.insurer || '详见产品信息'}</strong></div>
                        <div><span>方案项编号</span><strong className="break-all">{item?.id || '未提供'}</strong></div>
                        <div><span>方案编号</span><strong className="break-all">{plan?.id || '未提供'}</strong></div>
                        <div><span>当前状态</span><strong>{item?.status === 'insured' ? '已投保' : '未投保'}</strong></div>
                      </div>
                    </>
                  ) : null}

                  {currentStep === 4 ? (
                    <>
                      <p>请确认方案项信息。点击“确认投保”后，后端会把方案项标记为已投保，并同步生成教学保单数据。</p>
                      <div className="application-info-grid">
                        <div><span>投保产品</span><strong>{productName}</strong></div>
                        <div><span>年缴预算参考</span><strong>{currentBudget !== null && currentBudget !== undefined ? `¥${formatMoney(currentBudget)} / 年` : '未设置'}</strong></div>
                        <div><span>操作方式</span><strong>标记方案项并同步教学保单</strong></div>
                      </div>
                      <Alert
                        type="info"
                        showIcon
                        message="不收取真实费用"
                        description="本演示不会发起真实支付；点击确认仅调用方案项“标记已投保”接口。"
                      />
                      <Checkbox
                        checked={Boolean(acknowledged[4])}
                        onChange={(event) => setAcknowledged((current) => ({ ...current, 4: event.target.checked }))}
                      >
                        我已核对以上信息，确认完成本次演示投保
                      </Checkbox>
                    </>
                  ) : null}

                  <div className="application-actions">
                    {currentStep > 0 ? (
                      <Button size="large" onClick={() => setCurrentStep((step) => Math.max(0, step - 1))}>
                        上一步
                      </Button>
                    ) : null}
                    {isLastStep ? (
                      <Button
                        type="primary"
                        size="large"
                        icon={<PayCircleOutlined />}
                        loading={submitting}
                        disabled={!canContinue || !planId || !itemId}
                        onClick={() => void pay()}
                      >
                        确认投保
                      </Button>
                    ) : (
                      <Button
                        type="primary"
                        size="large"
                        disabled={!canContinue}
                        onClick={() => setCurrentStep((step) => step + 1)}
                      >
                        下一步
                      </Button>
                    )}
                  </div>
                </div>
              )}

              <div className="application-steps-note">
                <WalletOutlined />
                <span>流程提示：本页面只完成方案项投保演示，不包含真实核保、支付或保险公司出单。</span>
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
