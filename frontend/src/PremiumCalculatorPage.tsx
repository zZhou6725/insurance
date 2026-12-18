import {
  CalculatorOutlined,
  CheckCircleFilled,
  ClockCircleOutlined,
  InfoCircleOutlined,
  ShoppingCartOutlined,
} from '@ant-design/icons';
import { Alert, Button, InputNumber, Select, Skeleton } from 'antd';
import { useEffect, useMemo, useState } from 'react';
import type { FormEvent } from 'react';

import { SiteHeader } from './SiteHeader';
import { ApiError, calculatePremium, createOrder, getPricingSchema, getProduct } from './api';
import { CATEGORY_LABELS } from './categoryLabels';
import { formatDateTime, formatMoney } from './formatters';
import { navigate } from './router';
import type {
  AuthSession,
  Order,
  PricingField,
  PricingFieldOption,
  PricingOption,
  PricingSchemaResponse,
  Product,
  PremiumQuote,
} from './types';
import { EmptyBlock, ErrorBlock } from './ui';

interface PremiumCalculatorPageProps {
  productId: string;
  session: AuthSession | null;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
}

function normalizeOption(option: PricingOption, money = false): PricingFieldOption {
  if (option && typeof option === 'object') return option;
  return {
    value: option,
    label: money && typeof option === 'number' ? `¥${formatMoney(option)}` : String(option),
  };
}

function isPlanField(field: PricingField): boolean {
  return field.type === 'plan_select' || field.key === 'plan_code';
}

function fieldInputKind(field: PricingField): 'choice' | 'select' | 'number' {
  if (isPlanField(field)) return 'choice';
  if (Array.isArray(field.options) && field.options.length > 0) return 'select';
  return 'number';
}

export function PremiumCalculatorPage({
  productId,
  session,
  onRequireAuth,
  onLogout,
}: PremiumCalculatorPageProps) {
  const [product, setProduct] = useState<Product | null>(null);
  const [pricing, setPricing] = useState<PricingSchemaResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [schemaMissing, setSchemaMissing] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  const [answers, setAnswers] = useState<Record<string, unknown>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [calculating, setCalculating] = useState(false);
  const [quote, setQuote] = useState<PremiumQuote | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);

  const [ordering, setOrdering] = useState(false);
  const [orderError, setOrderError] = useState<string | null>(null);
  const [createdOrder, setCreatedOrder] = useState<Order | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      setLoading(true);
      setError(null);
      setSchemaMissing(false);
      setQuote(null);
      setQuoteError(null);
      setOrderError(null);
      setCreatedOrder(null);
      try {
        const data = await getProduct(productId);
        if (ignore) return;
        setProduct(data);
      } catch (reason) {
        if (!ignore) {
          setError(reason instanceof Error ? reason.message : '产品信息加载失败');
          setLoading(false);
        }
        return;
      }

      try {
        const schema = await getPricingSchema(productId);
        if (ignore) return;
        setPricing(schema);
        const initial: Record<string, unknown> = {};
        const planField = schema.schema.fields.find(isPlanField);
        if (planField) {
          const planOptions = (
            (planField.options_ref === 'plan_options' || !planField.options
              ? schema.schema.plan_options
              : planField.options) ?? []
          ).map((option) => normalizeOption(option));
          if (planOptions.length > 0) {
            initial[planField.key] = planOptions[0].value;
          }
        }
        setAnswers(initial);
      } catch (reason) {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 404) setSchemaMissing(true);
        else setError(reason instanceof Error ? reason.message : '试算模板加载失败');
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    void load();
    return () => {
      ignore = true;
    };
  }, [productId, reloadKey]);

  const planField = pricing?.schema.fields.find(isPlanField) ?? null;
  const planOptions = useMemo<PricingFieldOption[]>(() => {
    if (!planField || !pricing) return [];
    const source = (
      (planField.options_ref === 'plan_options' || !planField.options
        ? pricing.schema.plan_options
        : planField.options) ?? []
    );
    return source.map((option) => normalizeOption(option));
  }, [planField, pricing]);

  function updateAnswer(key: string, value: unknown) {
    setAnswers((current) => ({ ...current, [key]: value }));
    setFormError(null);
  }

  function validateRequired(): boolean {
    if (!pricing) return false;
    const missing = pricing.schema.fields.find((field) => {
      if (!field.required) return false;
      const value = answers[field.key];
      return value === undefined || value === null || value === '';
    });
    if (missing) {
      setFormError(`请先填写「${missing.label}」`);
      return false;
    }
    return true;
  }

  async function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!pricing || calculating || !validateRequired()) return;
    setCalculating(true);
    setFormError(null);
    setQuoteError(null);
    setOrderError(null);
    setCreatedOrder(null);
    try {
      const result = await calculatePremium({
        product_id: Number(productId),
        scenario: pricing.scenario,
        answers,
      });
      setQuote(result);
    } catch (reason) {
      setQuoteError(reason instanceof Error ? reason.message : '保费测算失败，请稍后重试');
    } finally {
      setCalculating(false);
    }
  }

  async function makeOrder() {
    if (!quote || !product || ordering) return;
    if (!session) {
      onRequireAuth(`${window.location.pathname}${window.location.search}`);
      return;
    }
    setOrdering(true);
    setOrderError(null);
    try {
      const order = await createOrder({
        quote_ids: [quote.quote_id],
        idempotency_key: `quote-${quote.quote_id}`,
        items: [{ quote_id: quote.quote_id, product_id: product.id }],
        recommendation_snapshot: {
          source: 'premium_calculator',
          product_id: product.id,
          product_name: product.name,
          plan_code: quote.plan_code,
        },
      });
      setCreatedOrder(order);
    } catch (reason) {
      setOrderError(reason instanceof Error ? reason.message : '订单创建失败，请稍后重试');
    } finally {
      setOrdering(false);
    }
  }

  function renderField(field: PricingField) {
    const value = answers[field.key];
    const kind = fieldInputKind(field);
    const label = (
      <label className="calc-field__label" htmlFor={`pricing-${field.key}`}>
        {field.label}
        {field.required ? <span aria-label="必填">*</span> : <em>选填</em>}
      </label>
    );

    if (kind === 'choice') {
      return (
        <div className="calc-field calc-field--wide" key={field.key}>
          {label}
          <div className="plan-choice-grid" role="radiogroup" aria-label={field.label}>
            {planOptions.map((option) => {
              const selected = value === option.value;
              return (
                <button
                  key={String(option.value)}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  className={`plan-choice${selected ? ' is-selected' : ''}`}
                  onClick={() => updateAnswer(field.key, option.value)}
                >
                  <span className="plan-choice__radio">{selected ? <CheckCircleFilled /> : null}</span>
                  <span>
                    <strong>{option.label}</strong>
                    {option.description ? <small>{option.description}</small> : null}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      );
    }

    if (kind === 'select') {
      const options = (field.options ?? []).map((option) =>
        normalizeOption(option, field.type === 'money'),
      );
      return (
        <div className="calc-field" key={field.key}>
          {label}
          <Select
            id={`pricing-${field.key}`}
            size="large"
            value={value === undefined || value === null ? undefined : value}
            options={options.map((option) => ({ value: option.value, label: option.label }))}
            placeholder={`请选择${field.label}`}
            onChange={(next) => updateAnswer(field.key, next)}
          />
        </div>
      );
    }

    return (
      <div className="calc-field" key={field.key}>
        {label}
        <InputNumber
          id={`pricing-${field.key}`}
          size="large"
          value={typeof value === 'number' ? value : undefined}
          min={field.min}
          max={field.max}
          precision={field.type === 'integer' ? 0 : undefined}
          placeholder={`请输入${field.label}`}
          style={{ width: '100%' }}
          onChange={(next) => updateAnswer(field.key, next ?? undefined)}
        />
        {field.min !== undefined || field.max !== undefined ? (
          <small className="calc-field__hint">
            可填范围：{field.min ?? '不限'} – {field.max ?? '不限'}
          </small>
        ) : null}
      </div>
    );
  }

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <nav className="breadcrumbs" aria-label="面包屑">
          <a href="/" onClick={(event) => { event.preventDefault(); navigate('/'); }}>保险产品</a>
          <span>/</span>
          {product ? (
            <a
              href={`/products/${product.id}`}
              onClick={(event) => { event.preventDefault(); navigate(`/products/${product.id}`); }}
            >
              {product.name}
            </a>
          ) : <span>产品详情</span>}
          <span>/</span>
          <strong>保费测算</strong>
        </nav>

        {loading ? (
          <div className="surface-card detail-loading"><Skeleton active paragraph={{ rows: 9 }} /></div>
        ) : error ? (
          <ErrorBlock
            title="保费试算暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : schemaMissing ? (
          <EmptyBlock
            title="这款产品暂未配置试算模板"
            description="你仍然可以查看产品详情，或让智能顾问根据现有信息为你说明保障内容。"
            action={(
              <div className="button-row">
                <Button onClick={() => navigate(`/products/${productId}`)}>返回产品详情</Button>
                <Button type="primary" onClick={() => navigate('/advisor')}>咨询智能顾问</Button>
              </div>
            )}
          />
        ) : product && pricing ? (
          <>
            <section className="page-heading page-heading--split">
              <div>
                <span className="eyebrow">保费试算 · {pricing.schema_version}</span>
                <h1>{pricing.schema.title || `${product.name}试算`}</h1>
                <p>按试算模板填写信息，由商城业务能力返回模拟保费和计算明细。</p>
              </div>
              <div className="heading-product-chip">
                {product.image_url ? (
                  <img src={product.image_url} alt="" referrerPolicy="no-referrer" />
                ) : null}
                <div>
                  <strong>{product.name}</strong>
                  <span>{CATEGORY_LABELS[product.category] ?? product.category} · {product.insurer}</span>
                </div>
              </div>
            </section>

            <div className="calculator-layout">
              <form className="surface-card calculator-form" onSubmit={(event) => void calculate(event)} noValidate>
                <div className="card-heading">
                  <div>
                    <span className="eyebrow">填写试算条件</span>
                    <h2>你的保障计划</h2>
                  </div>
                  <span className="step-count">{pricing.schema.fields.length} 项条件</span>
                </div>
                {formError ? (
                  <Alert className="form-alert" type="warning" showIcon message={formError} />
                ) : null}
                <div className="calc-fields">
                  {pricing.schema.fields.map(renderField)}
                </div>
                <div className="calc-actions">
                  <span><InfoCircleOutlined /> 下列金额为教学模拟结果，不构成真实保险报价</span>
                  <Button
                    type="primary"
                    size="large"
                    htmlType="submit"
                    icon={<CalculatorOutlined />}
                    loading={calculating}
                  >
                    {calculating ? '正在测算…' : '立即测算保费'}
                  </Button>
                </div>
              </form>

              <aside className="calculator-result">
                {quoteError ? (
                  <Alert type="error" showIcon message="测算失败" description={quoteError} />
                ) : null}
                {!quote && !quoteError ? (
                  <div className="surface-card result-placeholder">
                    <div className="result-placeholder__icon"><CalculatorOutlined /></div>
                    <h2>测算结果会显示在这里</h2>
                    <p>填写左侧条件后点击“立即测算保费”，即可查看年缴保费、费用明细与有效期。</p>
                  </div>
                ) : null}
                {quote ? (
                  <section className="surface-card quote-result">
                    <span className="eyebrow">模拟测算结果</span>
                    <div className="quote-result__price">
                      <small>¥</small>
                      <strong>{formatMoney(quote.annual_premium, true)}</strong>
                      <span>/ {quote.payment_frequency === 'annual' ? '年' : quote.payment_frequency}</span>
                    </div>
                    <div className="quote-result__tags">
                      <span>计划：{quote.plan_code}</span>
                      <span>计价：{quote.pricing_mode}</span>
                    </div>
                    <dl className="quote-meta">
                      <div><dt>报价编号</dt><dd>{quote.quote_id}</dd></div>
                      <div>
                        <dt>有效期至</dt>
                        <dd><ClockCircleOutlined /> {formatDateTime(quote.expires_at)}</dd>
                      </div>
                    </dl>
                    {quote.breakdown?.length ? (
                      <div className="quote-breakdown">
                        <h3>保费明细</h3>
                        {quote.breakdown.map((item) => (
                          <div key={`${item.item}-${item.name}`}>
                            <span>{item.name}</span>
                            <strong>¥{formatMoney(item.premium, true)}</strong>
                          </div>
                        ))}
                      </div>
                    ) : null}
                    {quote.warnings?.length ? (
                      <Alert
                        className="quote-warning"
                        type="warning"
                        showIcon
                        message="风险提示"
                        description={(
                          <ul>
                            {quote.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                          </ul>
                        )}
                      />
                    ) : null}
                    {orderError ? (
                      <Alert className="form-alert" type="error" showIcon message={orderError} />
                    ) : null}
                    {createdOrder ? (
                      <Alert
                        className="form-alert"
                        type="success"
                        showIcon
                        message="订单已创建"
                        description={(
                          <div>
                            <p>订单号：{createdOrder.order_number}，状态：{createdOrder.status}</p>
                            <Button size="small" type="primary" onClick={() => navigate('/orders')}>
                              查看我的订单
                            </Button>
                          </div>
                        )}
                      />
                    ) : (
                      <Button
                        type="primary"
                        size="large"
                        block
                        icon={<ShoppingCartOutlined />}
                        loading={ordering}
                        onClick={() => void makeOrder()}
                      >
                        {session ? '用此报价创建订单' : '登录后创建订单'}
                      </Button>
                    )}
                    <p className="quote-result__footnote">报价有有效期，请在有效期内使用。</p>
                  </section>
                ) : null}
              </aside>
            </div>
          </>
        ) : null}
      </main>
      <footer className="site-footer">测算结果为教学模拟数据，不构成真实保险报价或承保承诺。</footer>
    </div>
  );
}
