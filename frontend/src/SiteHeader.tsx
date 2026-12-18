import {
  CustomerServiceOutlined,
  LoginOutlined,
  LogoutOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons';
import { Button } from 'antd';
import type { MouseEvent } from 'react';

import { navigate, useAppLocation } from './router';
import type { AuthSession } from './types';

interface SiteHeaderProps {
  session: AuthSession | null;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
}

const NAV_ITEMS = [
  { to: '/', label: '保险产品', match: (path: string) => path === '/' || path.startsWith('/products') },
  { to: '/plans', label: '保障方案', match: (path: string) => path.startsWith('/plans') || path === '/apply' },
  { to: '/policies', label: '我的保单', match: (path: string) => path.startsWith('/policies') },
  { to: '/claims', label: '理赔服务', match: (path: string) => path.startsWith('/claims') },
  { to: '/orders', label: '我的订单', match: (path: string) => path.startsWith('/orders') },
];

function go(event: MouseEvent<HTMLAnchorElement>, to: string) {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  navigate(to);
}

export function SiteHeader({ session, onRequireAuth, onLogout }: SiteHeaderProps) {
  const { pathname } = useAppLocation();

  return (
    <header className="site-header">
      <div className="site-header__inner">
        <a
          className="brand"
          href="/"
          aria-label="安心保首页"
          onClick={(event) => go(event, '/')}
        >
          <span className="brand__mark"><SafetyCertificateOutlined /></span>
          <span><strong>安心保</strong><small>保险优选平台</small></span>
        </a>

        <nav className="site-nav" aria-label="主导航">
          {NAV_ITEMS.map((item) => (
            <a
              key={item.to}
              href={item.to}
              className={item.match(pathname) ? 'is-active' : undefined}
              aria-current={item.match(pathname) ? 'page' : undefined}
              onClick={(event) => go(event, item.to)}
            >
              {item.label}
            </a>
          ))}
        </nav>

        <div className="site-actions">
          <Button
            className="header-advisor"
            type="text"
            icon={<CustomerServiceOutlined />}
            onClick={() => {
              if (session) navigate('/advisor');
              else onRequireAuth('/advisor');
            }}
          >
            <span className="header-advisor__label">智能顾问</span>
          </Button>
          {session ? (
            <>
              <span className="user-name">{session.user.displayName || session.user.username}</span>
              <Button
                className="header-logout"
                type="text"
                icon={<LogoutOutlined />}
                onClick={onLogout}
              >
                退出
              </Button>
            </>
          ) : (
            <Button
              className="header-login"
              type="text"
              icon={<LoginOutlined />}
              onClick={() => onRequireAuth()}
            >
              登录
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}
