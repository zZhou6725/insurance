import { CustomerServiceOutlined } from '@ant-design/icons';
import { Alert, Button, Empty, Pagination, Segmented, Skeleton } from 'antd';
import { useEffect, useState } from 'react';

import { SiteHeader } from './SiteHeader';
import { listProductsPage } from './api';
import { ProductCard } from './ProductCard';
import { navigate } from './router';
import type { AuthSession, InsuranceCategory, Product } from './types';

type CategoryFilter = InsuranceCategory | 'all';

const CATEGORY_OPTIONS: Array<{ label: string; value: CategoryFilter }> = [
  { label: '全部', value: 'all' },
  { label: '医疗险', value: 'medical' },
  { label: '重疾险', value: 'critical_illness' },
  { label: '寿险', value: 'life' },
  { label: '意外险', value: 'accident' },
];

const PAGE_SIZE = 6;

interface HomePageProps {
  session: AuthSession | null;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
}

export function HomePage({ session, onRequireAuth, onLogout }: HomePageProps) {
  const [category, setCategory] = useState<CategoryFilter>('all');
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    listProductsPage(category, page, PAGE_SIZE, controller.signal)
      .then((res) => {
        setProducts(res.items);
        setTotal(res.total);
        const maxPage = Math.max(1, Math.ceil(res.total / PAGE_SIZE));
        if (page > maxPage) setPage(maxPage);
      })
      .catch((reason) => {
        if (reason instanceof DOMException && reason.name === 'AbortError') return;
        setError(reason instanceof Error ? reason.message : '产品加载失败');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [category, page, reloadKey]);

  function consult() {
    if (session) navigate('/advisor');
    else onRequireAuth('/advisor');
  }

  return (
    <div className="page-shell">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />

      <main>
        <section className="intro-band">
          <div>
            <span className="intro-band__eyebrow">安心选 · 明白保</span>
            <h1>选对保障，更从容地面对生活</h1>
            <p>汇集多家保险公司产品，按需求清晰比较，保费以实际试算结果为准。</p>
          </div>
          <Button type="primary" ghost icon={<CustomerServiceOutlined />} onClick={consult}>
            让顾问帮我选
          </Button>
        </section>

        <section className="products-section" id="products">
          <div className="products-heading">
            <div>
              <h2>保险产品</h2>
              <p>根据保障需求选择合适的产品类型</p>
            </div>
            <span>{loading ? '正在加载' : `共 ${total} 款产品`}</span>
          </div>

          <div className="products-toolbar">
            <div className="category-filter" aria-label="按保险类型筛选">
              <Segmented<CategoryFilter>
                value={category}
                options={CATEGORY_OPTIONS}
                onChange={(val) => {
                  setCategory(val);
                  setPage(1);
                }}
              />
            </div>
            <Pagination
              className="products-pagination"
              size="small"
              current={page}
              pageSize={PAGE_SIZE}
              total={total}
              hideOnSinglePage
              showSizeChanger={false}
              disabled={loading}
              onChange={setPage}
            />
          </div>

          {error ? (
            <Alert
              className="products-alert"
              type="error"
              showIcon
              message="产品加载失败"
              description={error}
              action={<Button onClick={() => setReloadKey((value) => value + 1)}>重新加载</Button>}
            />
          ) : null}

          {loading ? (
            <div className="product-grid" aria-label="产品加载中">
              {Array.from({ length: 6 }, (_, index) => (
                <div className="product-skeleton" key={index}><Skeleton active /></div>
              ))}
            </div>
          ) : products.length ? (
            <div className="product-grid">
              {products.map((product) => (
                <ProductCard
                  key={product.id}
                  product={product}
                  onView={(item) => navigate(`/products/${item.id}`)}
                />
              ))}
            </div>
          ) : (
            <Empty description="该类型暂时没有可展示的产品" />
          )}
        </section>

        <section className="service-strip" id="service">
          <div><strong>多家产品</strong><span>覆盖常见保障需求</span></div>
          <div><strong>信息清晰</strong><span>条款重点集中展示</span></div>
          <div><strong>顾问协助</strong><span>按预算和需求组合建议</span></div>
        </section>
      </main>

      <footer className="site-footer">保险产品信息仅供参考，具体保障责任以保险合同和实际投保页面为准。</footer>
    </div>
  );
}
