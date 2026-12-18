import {
  ArrowRightOutlined,
  CheckCircleOutlined,
  CustomerServiceOutlined,
  FilePdfOutlined,
  SafetyCertificateOutlined,
  TeamOutlined,
} from '@ant-design/icons';
import { Button, Skeleton } from 'antd';
import { useEffect, useState } from 'react';

import { SiteHeader } from './SiteHeader';
import { getProduct } from './api';
import { CATEGORY_LABELS } from './categoryLabels';
import { formatMoney } from './formatters';
import { navigate } from './router';
import type { AuthSession, Product } from './types';
import { EmptyBlock, ErrorBlock } from './ui';

interface ProductDetailPageProps {
  productId: string;
  session: AuthSession | null;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
}

export function ProductDetailPage({
  productId,
  session,
  onRequireAuth,
  onLogout,
}: ProductDetailPageProps) {
  const [product, setProduct] = useState<Product | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [imageFailed, setImageFailed] = useState(false);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    setImageFailed(false);
    getProduct(productId)
      .then((data) => {
        if (!ignore) setProduct(data);
      })
      .catch((reason) => {
        if (!ignore) setError(reason instanceof Error ? reason.message : '产品详情加载失败');
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [productId, reloadKey]);

  function consult() {
    if (session) navigate('/advisor');
    else onRequireAuth('/advisor');
  }

  const categoryLabel = product ? CATEGORY_LABELS[product.category] ?? product.category : '';
  const hasRange = product && product.max_premium !== null && product.max_premium !== undefined;

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <nav className="breadcrumbs" aria-label="面包屑">
          <a href="/" onClick={(event) => { event.preventDefault(); navigate('/'); }}>保险产品</a>
          <span>/</span>
          <span>{categoryLabel || '产品详情'}</span>
          <span>/</span>
          <strong>{product?.name ?? '产品详情'}</strong>
        </nav>

        {loading ? (
          <div className="surface-card detail-loading"><Skeleton active paragraph={{ rows: 8 }} /></div>
        ) : error ? (
          <ErrorBlock
            title="产品详情暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : !product ? (
          <EmptyBlock
            title="没有找到这款产品"
            description="它可能已经下架，或者链接中的产品编号有误。"
            action={<Button onClick={() => navigate('/')}>返回产品商城</Button>}
          />
        ) : (
          <>
            <section className="product-detail-hero">
              <div className="product-detail-hero__media">
                {product.image_url && !imageFailed ? (
                  <img
                    src={product.image_url}
                    alt={product.name}
                    referrerPolicy="no-referrer"
                    onError={() => setImageFailed(true)}
                  />
                ) : (
                  <div className="product-detail-hero__fallback">
                    <SafetyCertificateOutlined />
                    <span>{categoryLabel}</span>
                  </div>
                )}
              </div>

              <div className="product-detail-hero__content">
                <div className="product-detail-hero__badges">
                  <span className="soft-badge">{categoryLabel}</span>
                  <span className="soft-badge soft-badge--muted">{product.insurer}</span>
                </div>
                <h1>{product.name}</h1>
                <p className="product-detail-hero__desc">{product.description || '产品介绍以保险公司提供的条款为准。'}</p>
                {Array.isArray(product.highlights) && product.highlights.length > 0 ? (
                  <ul className="highlight-list">
                    {product.highlights.map((item) => (
                      <li key={item}><CheckCircleOutlined />{item}</li>
                    ))}
                  </ul>
                ) : null}
                <div className="product-detail-hero__meta">
                  <span><TeamOutlined />适合人群：{product.target_group || '以投保页面为准'}</span>
                  <span><FilePdfOutlined />主条款：{product.clause_name || '详见保险合同'}</span>
                </div>
              </div>

              <aside className="product-price-panel">
                <span className="product-price-panel__label">年缴保费参考</span>
                {product.min_premium === null || product.min_premium === undefined ? (
                  <strong className="product-price-panel__pending">待测算</strong>
                ) : (
                  <div className="product-price-panel__price">
                    <small>¥</small>
                    <strong>{formatMoney(product.min_premium)}</strong>
                    <span>起</span>
                  </div>
                )}
                {hasRange ? (
                  <p>参考区间 ¥{formatMoney(product.min_premium)} – ¥{formatMoney(product.max_premium)} / 年</p>
                ) : (
                  <p>具体保费与承保条件以测算和保险公司结果为准。</p>
                )}
                <Button
                  type="primary"
                  size="large"
                  block
                  icon={<ArrowRightOutlined />}
                  onClick={() => navigate(`/products/${product.id}/quote`)}
                >
                  测算我的保费
                </Button>
                <Button size="large" block icon={<CustomerServiceOutlined />} onClick={consult}>
                  咨询智能顾问
                </Button>
                <div className="product-price-panel__note">
                  <SafetyCertificateOutlined />
                  <span>教学演示环境，试算结果不构成真实保险报价。</span>
                </div>
              </aside>
            </section>

            <div className="detail-grid">
              <div className="detail-grid__main">
                <section className="surface-card">
                  <div className="section-heading">
                    <span>01</span>
                    <div>
                      <h2>保障亮点</h2>
                      <p>先看核心保障，再结合条款确认责任范围</p>
                    </div>
                  </div>
                  {Array.isArray(product.highlights) && product.highlights.length > 0 ? (
                    <div className="highlight-card-grid">
                      {product.highlights.map((item, index) => (
                        <div className="highlight-card" key={item}>
                          <span>{String(index + 1).padStart(2, '0')}</span>
                          <strong>{item}</strong>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="muted-text">暂无产品亮点信息，可以向智能顾问询问具体保障责任。</p>
                  )}
                </section>

                <section className="surface-card clause-card">
                  <div className="clause-card__icon"><FilePdfOutlined /></div>
                  <div className="clause-card__body">
                    <span className="eyebrow">主条款文件</span>
                    <h2>{product.clause_name}</h2>
                    <p>条款中的保险责任、责任免除、等待期和理赔条件，都会影响最终承保与理赔结果。</p>
                    <Button onClick={consult}>让顾问帮我解读条款</Button>
                  </div>
                </section>
              </div>

              <aside className="detail-grid__side">
                <section className="surface-card side-note-card">
                  <h2>投保前，先确认这三件事</h2>
                  <ol>
                    <li><strong>看清保障范围</strong><span>关注保险责任、免赔额、赔付比例和医院范围。</span></li>
                    <li><strong>核对健康告知</strong><span>如实填写健康状况，避免影响后续理赔。</span></li>
                    <li><strong>确认保费与预算</strong><span>先试算，再决定是否保存方案或进入投保流程。</span></li>
                  </ol>
                </section>
              </aside>
            </div>
          </>
        )}
      </main>
      <footer className="site-footer">保险产品信息仅供参考，具体保障责任以保险合同和实际投保页面为准。</footer>
    </div>
  );
}
