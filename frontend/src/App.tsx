import { SafetyCertificateOutlined } from '@ant-design/icons';
import { Button } from 'antd';
import { useCallback, useState } from 'react';
import type { ReactNode } from 'react';

import { AdvisorPage } from './AdvisorPage';
import { ApplicationPage } from './ApplicationPage';
import { AuthModal } from './AuthModal';
import { ClaimDetailPage, ClaimGuidePage, ClaimsPage } from './ClaimsPage';
import { OrdersPage } from './OrdersPage';
import { PlanDetailPage, PlansPage } from './PlansPage';
import { PoliciesPage, PolicyDetailPage } from './PoliciesPage';
import { PremiumCalculatorPage } from './PremiumCalculatorPage';
import { ProductDetailPage } from './ProductDetailPage';
import { SiteHeader } from './SiteHeader';
import { clearSession, readSession, saveSession } from './auth';
import { logoutUser } from './api';
import { HomePage } from './HomePage';
import { navigate, useAppLocation } from './router';
import type { AuthSession } from './types';

function AuthGate({
  title,
  description,
  onRequireAuth,
  onLogout,
}: {
  title: string;
  description: string;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
}) {
  const current = `${window.location.pathname}${window.location.search}`;
  return (
    <div className="page-shell business-page">
      <SiteHeader session={null} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <section className="auth-gate surface-card">
          <div className="auth-gate__icon"><SafetyCertificateOutlined /></div>
          <span className="eyebrow">需要登录</span>
          <h1>{title}</h1>
          <p>{description}</p>
          <div className="button-row button-row--center">
            <Button type="primary" size="large" onClick={() => onRequireAuth(current)}>
              登录后继续
            </Button>
            <Button size="large" onClick={() => navigate('/')}>先看看产品</Button>
          </div>
        </section>
      </main>
    </div>
  );
}

function NotFoundPage({
  onRequireAuth,
  onLogout,
}: {
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
}) {
  return (
    <div className="page-shell business-page">
      <SiteHeader session={null} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <section className="auth-gate surface-card">
          <div className="auth-gate__icon"><SafetyCertificateOutlined /></div>
          <span className="eyebrow">404</span>
          <h1>没有找到这个页面</h1>
          <p>链接可能已变更，回到产品商城继续看看适合你的保障。</p>
          <div className="button-row button-row--center">
            <Button type="primary" size="large" onClick={() => navigate('/')}>返回商城首页</Button>
          </div>
        </section>
      </main>
    </div>
  );
}

export default function App() {
  const { pathname } = useAppLocation();
  const [session, setSession] = useState<AuthSession | null>(() => readSession());
  const [authOpen, setAuthOpen] = useState(false);
  const [pendingPath, setPendingPath] = useState<string | null>(null);

  const path = pathname.replace(/\/+$/, '') || '/';

  const requestAuth = useCallback((nextPath?: string) => {
    setPendingPath(nextPath || null);
    setAuthOpen(true);
  }, []);

  const authenticated = useCallback((nextSession: AuthSession) => {
    saveSession(nextSession);
    setSession(nextSession);
    setAuthOpen(false);
    if (pendingPath) {
      const target = pendingPath;
      setPendingPath(null);
      navigate(target);
    }
  }, [pendingPath]);

  const logout = useCallback(async () => {
    try {
      await logoutUser();
    } catch {
      // 即使后端会话已经失效，也清理本地登录态。
    }
    clearSession();
    setSession(null);
    navigate('/');
  }, []);

  const sessionExpired = useCallback(() => {
    const current = `${window.location.pathname}${window.location.search}`;
    clearSession();
    setSession(null);
    setPendingPath(current);
    setAuthOpen(true);
  }, []);

  const requireProtected = (title: string, description: string, node: ReactNode) => {
    if (session) return node;
    return (
      <AuthGate
        title={title}
        description={description}
        onRequireAuth={requestAuth}
        onLogout={() => void logout()}
      />
    );
  };

  let page: ReactNode;

  const productMatch = /^\/products\/(\d+)$/.exec(path);
  const quoteMatch = /^\/products\/(\d+)\/quote$/.exec(path);
  const planMatch = /^\/plans\/([^/]+)$/.exec(path);
  const policyMatch = /^\/policies\/([^/]+)$/.exec(path);
  const guideMatch = /^\/claims\/guide\/([^/]+)$/.exec(path);
  const claimMatch = /^\/claims\/([^/]+)$/.exec(path);

  if (path === '/') {
    page = (
      <HomePage
        session={session}
        onRequireAuth={requestAuth}
        onLogout={() => void logout()}
      />
    );
  } else if (path === '/advisor') {
    page = session ? (
      <AdvisorPage
        session={session}
        onBack={() => navigate('/')}
        onSessionExpired={sessionExpired}
        onApplyProduct={(target) => {
          const params = new URLSearchParams({
            product_id: target.productId,
            plan_id: target.planId,
            item_id: target.itemId,
          });
          navigate(`/apply?${params.toString()}`);
        }}
      />
    ) : (
      <AuthGate
        title="登录后使用智能顾问"
        description="智能顾问会结合你的需求推荐保障方案，并在你确认后关联到账户。"
        onRequireAuth={requestAuth}
        onLogout={() => void logout()}
      />
    );
  } else if (path === '/apply') {
    page = requireProtected(
      '登录后继续投保',
      '投保流程属于你的个人保障记录，登录后才能继续。',
      session ? (
        <ApplicationPage
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (productMatch) {
    page = (
      <ProductDetailPage
        productId={productMatch[1]}
        session={session}
        onRequireAuth={requestAuth}
        onLogout={() => void logout()}
      />
    );
  } else if (quoteMatch) {
    page = (
      <PremiumCalculatorPage
        productId={quoteMatch[1]}
        session={session}
        onRequireAuth={requestAuth}
        onLogout={() => void logout()}
      />
    );
  } else if (path === '/plans') {
    page = requireProtected(
      '登录后查看保障方案',
      '登录后才能查看智能顾问为你保存的方案和投保进度。',
      session ? (
        <PlansPage
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (planMatch) {
    page = requireProtected(
      '登录后查看方案详情',
      '这份方案关联到你的账户，请登录后继续查看。',
      session ? (
        <PlanDetailPage
          planId={decodeURIComponent(planMatch[1])}
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (path === '/policies') {
    page = requireProtected(
      '登录后查看我的保单',
      '保单包含被保人和保障信息，登录后才能查看。',
      session ? (
        <PoliciesPage
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (policyMatch) {
    page = requireProtected(
      '登录后查看保单详情',
      '这份保单属于你的个人保障记录，请登录后继续查看。',
      session ? (
        <PolicyDetailPage
          policyId={decodeURIComponent(policyMatch[1])}
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (path === '/claims') {
    page = requireProtected(
      '登录后查看理赔服务',
      '登录后才能查看理赔记录，并获取对应保单的理赔指引。',
      session ? (
        <ClaimsPage
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (guideMatch) {
    page = requireProtected(
      '登录后查看理赔指引',
      '理赔指引需要结合你的保单信息生成，请先登录。',
      session ? (
        <ClaimGuidePage
          policyId={decodeURIComponent(guideMatch[1])}
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (claimMatch) {
    page = requireProtected(
      '登录后查看理赔详情',
      '理赔记录属于你的个人业务信息，请登录后继续查看。',
      session ? (
        <ClaimDetailPage
          claimId={decodeURIComponent(claimMatch[1])}
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else if (path === '/orders') {
    page = requireProtected(
      '登录后查看我的订单',
      '订单关联到你的账户和报价信息，请登录后继续查看。',
      session ? (
        <OrdersPage
          session={session}
          onRequireAuth={requestAuth}
          onLogout={() => void logout()}
          onSessionExpired={sessionExpired}
        />
      ) : null,
    );
  } else {
    page = <NotFoundPage onRequireAuth={requestAuth} onLogout={() => void logout()} />;
  }

  return (
    <>
      {page}
      <AuthModal
        open={authOpen}
        onCancel={() => {
          setAuthOpen(false);
          setPendingPath(null);
        }}
        onSuccess={authenticated}
      />
    </>
  );
}
