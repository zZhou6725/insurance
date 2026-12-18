import {
  CalendarOutlined,
  CloseCircleOutlined,
  FileTextOutlined,
  ShoppingCartOutlined,
} from '@ant-design/icons';
import { Alert, Button, Drawer, Popconfirm } from 'antd';
import { useEffect, useState } from 'react';

import { SiteHeader } from './SiteHeader';
import { ApiError, cancelOrder, getOrder, listOrders } from './api';
import { ORDER_STATUS_LABELS, formatDateTime, formatMoney, plainText } from './formatters';
import { navigate } from './router';
import type { AuthSession, Order } from './types';
import { EmptyBlock, ErrorBlock, LoadingCards, StatusPill } from './ui';

interface OrdersPageProps {
  session: AuthSession;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}

function orderTone(status: string): 'success' | 'warning' | 'danger' | 'neutral' | 'info' {
  if (status === 'paid' || status === 'completed') return 'success';
  if (status === 'pending_payment' || status === 'pending_policy') return 'warning';
  if (status === 'cancelled') return 'danger';
  return 'neutral';
}

function OrderStatusPill({ status }: { status: string }) {
  return (
    <StatusPill tone={orderTone(status)}>
      {ORDER_STATUS_LABELS[status] ?? status ?? '未知'}
    </StatusPill>
  );
}

const SNAPSHOT_LABELS: Record<string, string> = {
  plan_name: '方案名称',
  product_name: '产品名称',
  source: '来源',
  plan_code: '保障计划',
  summary: '方案摘要',
};

function snapshotRows(value?: Record<string, unknown> | null): Array<[string, string]> {
  if (!value) return [];
  return Object.entries(value)
    .filter(([, item]) => item !== null && item !== undefined && item !== '')
    .map(([key, item]) => [SNAPSHOT_LABELS[key] ?? key, plainText(item)]);
}

function OrderCard({
  order,
  onOpen,
  onCancelled,
  onError,
}: {
  order: Order;
  onOpen: (order: Order) => void;
  onCancelled: (order: Order) => void;
  onError: (message: string) => void;
}) {
  const [cancelling, setCancelling] = useState(false);
  const canCancel = ['pending_payment', 'pending_policy'].includes(order.status);

  async function cancel() {
    setCancelling(true);
    try {
      onCancelled(await cancelOrder(order.id));
    } catch (reason) {
      onError(reason instanceof Error ? reason.message : '取消订单失败');
    } finally {
      setCancelling(false);
    }
  }

  return (
    <article className="record-card order-record-card">
      <div className="record-card__top">
        <div className="record-card__icon"><ShoppingCartOutlined /></div>
        <div className="record-card__title">
          <div>
            <h2>投保订单</h2>
            <span className="claim-number">{order.order_number}</span>
          </div>
          <p><CalendarOutlined /> 创建于 {formatDateTime(order.created_at)}</p>
        </div>
        <OrderStatusPill status={order.status} />
      </div>

      <dl className="record-facts record-facts--three">
        <div><dt>订单金额</dt><dd className="money-em">¥{formatMoney(order.total_premium, true)}</dd></div>
        <div><dt>报价数量</dt><dd>{order.quote_ids?.length ?? order.items?.length ?? 0} 个</dd></div>
        <div><dt>最近更新</dt><dd>{formatDateTime(order.updated_at)}</dd></div>
      </dl>

      <div className="order-card__items">
        {(order.items ?? []).slice(0, 3).map((item, index) => (
          <div key={`${item.quote_id}-${index}`}>
            <span>{item.product_name || `保险产品 #${item.product_id}`}</span>
            <small>报价 {item.quote_id}</small>
          </div>
        ))}
      </div>

      <div className="record-card__footer">
        <span>订单为早期投保演示能力</span>
        <div className="button-row">
          {canCancel ? (
            <Popconfirm
              title="确认取消这个订单？"
              description="取消后将无法继续使用该订单完成投保。"
              okText="确认取消"
              cancelText="暂不取消"
              onConfirm={() => void cancel()}
            >
              <Button danger icon={<CloseCircleOutlined />} loading={cancelling}>取消订单</Button>
            </Popconfirm>
          ) : null}
          <Button type="primary" ghost onClick={() => onOpen(order)}>查看订单详情</Button>
        </div>
      </div>
    </article>
  );
}

export function OrdersPage({
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: OrdersPageProps) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  const [selectedOrder, setSelectedOrder] = useState<Order | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    listOrders()
      .then((response) => {
        if (!ignore) setOrders(response.items ?? []);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(reason instanceof Error ? reason.message : '订单列表加载失败');
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [onSessionExpired, reloadKey]);

  async function openOrder(order: Order) {
    setSelectedOrder(order);
    setDetailError(null);
    setDetailLoading(true);
    try {
      setSelectedOrder(await getOrder(order.id));
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        setSelectedOrder(null);
        onSessionExpired();
      } else {
        setDetailError(reason instanceof Error ? reason.message : '订单详情刷新失败');
      }
    } finally {
      setDetailLoading(false);
    }
  }

  function handleCancelled(updated: Order) {
    setOrders((current) => current.map((order) => (order.id === updated.id ? updated : order)));
    if (selectedOrder?.id === updated.id) setSelectedOrder(updated);
    setActionError(null);
  }

  const detailSnapshot = snapshotRows(selectedOrder?.recommendation_snapshot);

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <section className="page-heading page-heading--split">
          <div>
            <span className="eyebrow">投保订单</span>
            <h1>我的订单</h1>
            <p>查看由保费测算创建过的投保订单、报价引用和当前处理状态。</p>
          </div>
          <Button size="large" icon={<FileTextOutlined />} onClick={() => navigate('/')}>
            去产品商城
          </Button>
        </section>

        <Alert
          className="claim-notice"
          type="info"
          showIcon
          message="订单是早期商城下单演示能力"
          description="当前投保演示主要通过保险方案和保单完成。订单状态不等同于保单生效状态，请以“我的保单”为准。"
        />

        {actionError ? (
          <Alert
            className="form-alert"
            type="error"
            showIcon
            closeIcon
            message={actionError}
            onClose={() => setActionError(null)}
          />
        ) : null}

        {loading ? (
          <LoadingCards count={3} />
        ) : error ? (
          <ErrorBlock
            title="订单暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : orders.length === 0 ? (
          <EmptyBlock
            title="还没有投保订单"
            description="可以先在产品详情页测算保费，再用生成的报价创建订单。"
            action={<Button type="primary" onClick={() => navigate('/')}>去产品商城看看</Button>}
          />
        ) : (
          <div className="record-list">
            {orders.map((order) => (
              <OrderCard
                key={order.id}
                order={order}
                onOpen={(item) => void openOrder(item)}
                onCancelled={handleCancelled}
                onError={setActionError}
              />
            ))}
          </div>
        )}
      </main>

      <Drawer
        open={selectedOrder !== null}
        width={620}
        title={selectedOrder?.order_number || '订单详情'}
        onClose={() => setSelectedOrder(null)}
      >
        {selectedOrder ? (
          <div className="order-drawer">
            {detailError ? <Alert type="warning" showIcon message={detailError} className="form-alert" /> : null}
            {detailLoading ? <p className="muted-text">正在刷新订单详情…</p> : null}
            <div className="order-drawer__summary">
              <div>
                <span>订单金额</span>
                <strong>¥{formatMoney(selectedOrder.total_premium, true)}</strong>
              </div>
              <OrderStatusPill status={selectedOrder.status} />
            </div>

            <dl className="info-list">
              <div><dt>订单号</dt><dd>{selectedOrder.order_number}</dd></div>
              <div><dt>订单 ID</dt><dd>{selectedOrder.id}</dd></div>
              <div><dt>确认 ID</dt><dd>{selectedOrder.confirmation_id || '未提供'}</dd></div>
              <div><dt>幂等键</dt><dd>{selectedOrder.idempotency_key || '未提供'}</dd></div>
              <div><dt>创建时间</dt><dd>{formatDateTime(selectedOrder.created_at)}</dd></div>
              <div><dt>最近更新</dt><dd>{formatDateTime(selectedOrder.updated_at)}</dd></div>
            </dl>

            <h3 className="drawer-section-title">订单项</h3>
            {selectedOrder.items?.length ? (
              <div className="order-drawer__items">
                {selectedOrder.items.map((item, index) => (
                  <div key={`${item.quote_id}-${index}`}>
                    <span><ShoppingCartOutlined /></span>
                    <div>
                      <strong>{item.product_name || `保险产品 #${item.product_id}`}</strong>
                      <small>产品 ID：{item.product_id}</small>
                      <small>报价 ID：{item.quote_id}</small>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="muted-text">订单中没有订单项。</p>
            )}

            {selectedOrder.quote_ids?.length ? (
              <>
                <h3 className="drawer-section-title">引用报价</h3>
                <ul className="plain-id-list">
                  {selectedOrder.quote_ids.map((quoteId) => <li key={quoteId}>{quoteId}</li>)}
                </ul>
              </>
            ) : null}

            {detailSnapshot.length ? (
              <>
                <h3 className="drawer-section-title">推荐快照</h3>
                <dl className="info-list">
                  {detailSnapshot.map(([label, value]) => (
                    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
                  ))}
                </dl>
              </>
            ) : null}
          </div>
        ) : null}
      </Drawer>
      <footer className="site-footer">订单状态与保单状态含义不同，请以保险公司最终承保结果为准。</footer>
    </div>
  );
}
