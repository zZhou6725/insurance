import { LockOutlined, MailOutlined, UserOutlined } from '@ant-design/icons';
import { Alert, Form, Input, Modal, Segmented } from 'antd';
import { useEffect, useState } from 'react';

import { loginUser, registerUser } from './api';
import type { AuthSession } from './types';

interface AuthModalProps {
  open: boolean;
  onCancel: () => void;
  onSuccess: (session: AuthSession) => void;
}

type AuthMode = 'login' | 'register';

interface LoginValues {
  username: string;
  password: string;
}

interface RegisterValues {
  username: string;
  email: string;
  password: string;
}

export function AuthModal({ open, onCancel, onSuccess }: AuthModalProps) {
  const [mode, setMode] = useState<AuthMode>('login');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (open) setError(null);
  }, [open, mode]);

  async function login(values: LoginValues) {
    setSubmitting(true);
    setError(null);
    try {
      onSuccess(await loginUser({
        username: values.username.trim(),
        password: values.password,
      }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '登录失败，请稍后重试');
    } finally {
      setSubmitting(false);
    }
  }

  async function register(values: RegisterValues) {
    setSubmitting(true);
    setError(null);
    try {
      onSuccess(await registerUser({
        username: values.username.trim(),
        email: values.email.trim(),
        password: values.password,
      }));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '注册失败，请稍后重试');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal
      open={open}
      title={null}
      footer={null}
      width={430}
      onCancel={onCancel}
      destroyOnHidden
      centered
    >
      <div className="auth-modal__header">
        <span className="auth-modal__eyebrow">安心保账户</span>
        <h2>{mode === 'login' ? '欢迎回来' : '创建你的保障账户'}</h2>
        <p>登录后可保存方案、查看保单并管理理赔服务</p>
      </div>

      <Segmented<AuthMode>
        block
        className="auth-mode-switch"
        value={mode}
        options={[
          { label: '登录', value: 'login' },
          { label: '注册', value: 'register' },
        ]}
        onChange={(value) => {
          setMode(value);
          setError(null);
        }}
      />

      {error ? (
        <Alert
          className="auth-modal__alert"
          type="error"
          showIcon
          message={error}
          closable
          onClose={() => setError(null)}
        />
      ) : null}

      {mode === 'login' ? (
        <Form<LoginValues>
          key="login"
          layout="vertical"
          requiredMark={false}
          initialValues={{ username: '', password: '' }}
          onFinish={(values) => void login(values)}
        >
          <Form.Item
            label="用户名或邮箱"
            name="username"
            rules={[{ required: true, whitespace: true, message: '请输入用户名或邮箱' }]}
          >
            <Input
              prefix={<UserOutlined />}
              size="large"
              autoComplete="username"
              placeholder="请输入用户名或邮箱"
            />
          </Form.Item>
          <Form.Item
            label="密码"
            name="password"
            rules={[{ required: true, message: '请输入密码' }]}
          >
            <Input.Password
              prefix={<LockOutlined />}
              size="large"
              autoComplete="current-password"
              placeholder="请输入密码"
            />
          </Form.Item>
          <button className="auth-submit" type="submit" disabled={submitting}>
            {submitting ? '正在登录…' : '登录'}
          </button>
        </Form>
      ) : (
        <Form<RegisterValues>
          key="register"
          layout="vertical"
          requiredMark={false}
          onFinish={(values) => void register(values)}
        >
          <Form.Item
            label="用户名"
            name="username"
            rules={[
              { required: true, whitespace: true, message: '请输入用户名' },
              { max: 80, message: '用户名最多 80 个字符' },
            ]}
          >
            <Input
              prefix={<UserOutlined />}
              size="large"
              autoComplete="username"
              placeholder="设置一个登录用户名"
            />
          </Form.Item>
          <Form.Item
            label="邮箱"
            name="email"
            rules={[
              { required: true, whitespace: true, message: '请输入邮箱' },
              { type: 'email', message: '请输入有效的邮箱地址' },
            ]}
          >
            <Input
              prefix={<MailOutlined />}
              size="large"
              type="email"
              autoComplete="email"
              placeholder="用于登录和接收账户信息"
            />
          </Form.Item>
          <Form.Item
            label="密码"
            name="password"
            extra="密码至少 6 位"
            rules={[
              { required: true, message: '请输入密码' },
              { min: 6, message: '密码至少需要 6 位' },
            ]}
          >
            <Input.Password
              prefix={<LockOutlined />}
              size="large"
              autoComplete="new-password"
              placeholder="请设置登录密码"
            />
          </Form.Item>
          <button className="auth-submit" type="submit" disabled={submitting}>
            {submitting ? '正在注册…' : '注册并登录'}
          </button>
        </Form>
      )}
      <p className="auth-modal__footnote">继续即表示你了解：演示结果不构成真实保险报价或承保承诺。</p>
    </Modal>
  );
}
