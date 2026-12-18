import { Alert, Button, Empty, Skeleton, Spin } from 'antd';
import type { ReactNode } from 'react';
import { ArrowLeftOutlined } from '@ant-design/icons';

import { navigate } from './router';

export function LoadingBlock({ label = '正在加载' }: { label?: string }) {
  return (
    <div className="page-loading" role="status" aria-live="polite">
      <Spin size="large" />
      <span>{label}</span>
    </div>
  );
}

export function LoadingCards({ count = 3 }: { count?: number }) {
  return (
    <div className="loading-card-grid" aria-label="内容加载中">
      {Array.from({ length: count }, (_, index) => (
        <div className="surface-card loading-card" key={index}>
          <Skeleton active paragraph={{ rows: 3 }} />
        </div>
      ))}
    </div>
  );
}

export function ErrorBlock({
  title = '暂时无法加载内容',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <Alert
      showIcon
      type="error"
      message={title}
      description={message}
      action={
        onRetry ? (
          <Button size="small" onClick={onRetry}>
            重新加载
          </Button>
        ) : undefined
      }
    />
  );
}

export function EmptyBlock({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-block">
      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={title} />
      {description ? <p>{description}</p> : null}
      {action ? <div className="empty-block__action">{action}</div> : null}
    </div>
  );
}

export function BackButton({ fallback = '/', label = '返回' }: { fallback?: string; label?: string }) {
  return (
    <Button
      type="text"
      className="back-button"
      icon={<ArrowLeftOutlined />}
      onClick={() => {
        if (window.history.length > 1) window.history.back();
        else navigate(fallback);
      }}
    >
      {label}
    </Button>
  );
}

export function StatusPill({
  tone = 'neutral',
  children,
}: {
  tone?: 'success' | 'warning' | 'danger' | 'info' | 'neutral';
  children: ReactNode;
}) {
  return <span className={`status-pill status-pill--${tone}`}>{children}</span>;
}
