import {
  CalendarOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  DownloadOutlined,
  FileSearchOutlined,
  FileTextOutlined,
  SafetyCertificateOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import { Alert, Button, Segmented, Skeleton, Steps } from 'antd';
import { useEffect, useState } from 'react';

import { SiteHeader } from './SiteHeader';
import {
  ApiError,
  CLAIM_APPLICATION_FORM_URL,
  getClaim,
  getClaimGuide,
  listClaims,
} from './api';
import {
  CLAIM_STATUS_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
} from './formatters';
import { navigate, useAppLocation } from './router';
import type { AuthSession, Claim, ClaimGuide } from './types';
import { BackButton, EmptyBlock, ErrorBlock, LoadingCards, StatusPill } from './ui';

interface ProtectedPageProps {
  session: AuthSession;
  onRequireAuth: (nextPath?: string) => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}

const CLAIM_FILTERS = [
  { label: '全部', value: 'all' },
  { label: '已提交', value: 'submitted' },
  { label: '审核中', value: 'reviewing' },
  { label: '已通过', value: 'approved' },
  { label: '已拒赔', value: 'rejected' },
  { label: '已支付', value: 'paid' },
];

const CLAIM_TYPE_LABELS: Record<string, string> = {
  medical: '医疗理赔',
  accident: '意外理赔',
  critical_illness: '重疾理赔',
  life: '寿险理赔',
};

export function claimStatusTone(status: string): 'success' | 'warning' | 'danger' | 'info' | 'neutral' {
  if (status === 'paid' || status === 'approved') return 'success';
  if (status === 'reviewing' || status === 'submitted') return 'warning';
  if (status === 'rejected') return 'danger';
  return 'neutral';
}

function ClaimStatusPill({ status }: { status: string }) {
  return (
    <StatusPill tone={claimStatusTone(status)}>
      {CLAIM_STATUS_LABELS[status] ?? status ?? '未知'}
    </StatusPill>
  );
}

function ClaimCard({ claim }: { claim: Claim }) {
  const policyNumber = claim.policy?.policy_number || claim.policy_id;
  return (
    <article className="record-card claim-record-card">
      <div className="record-card__top">
        <div className="record-card__icon"><FileSearchOutlined /></div>
        <div className="record-card__title">
          <div>
            <h2>{CLAIM_TYPE_LABELS[claim.claim_type] ?? claim.claim_type}</h2>
            <span className="claim-number">{claim.claim_number}</span>
          </div>
          <p>关联保单：<strong>{policyNumber}</strong></p>
        </div>
        <ClaimStatusPill status={claim.status} />
      </div>

      {claim.status_message ? <p className="claim-message">{claim.status_message}</p> : null}
      {claim.description ? <p className="claim-description">{claim.description}</p> : null}

      <dl className="record-facts record-facts--three">
        <div><dt>申请金额</dt><dd>{claim.amount ? `¥${formatMoney(claim.amount, true)}` : '以审核结果为准'}</dd></div>
        <div><dt><CalendarOutlined /> 提交时间</dt><dd>{formatDate(claim.submitted_at)}</dd></div>
        <div><dt><ClockCircleOutlined /> 最近更新</dt><dd>{formatDate(claim.updated_at)}</dd></div>
      </dl>

      <div className="record-card__footer">
        <span>理赔由承保公司受理和审核</span>
        <div className="button-row">
          <Button onClick={() => navigate(`/claims/guide/${encodeURIComponent(claim.policy_id)}`)}>
            理赔指引
          </Button>
          <Button type="primary" ghost onClick={() => navigate(`/claims/${encodeURIComponent(claim.id)}`)}>
            查看详情
          </Button>
        </div>
      </div>
    </article>
  );
}

export function ClaimsPage({
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ProtectedPageProps) {
  const { search } = useAppLocation();
  const policyId = new URLSearchParams(search).get('policy_id') || undefined;
  const [status, setStatus] = useState('all');
  const [claims, setClaims] = useState<Claim[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    listClaims({ status: status === 'all' ? undefined : status, policy_id: policyId })
      .then((response) => {
        if (!ignore) setClaims(response.items ?? []);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(reason instanceof Error ? reason.message : '理赔记录加载失败');
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [onSessionExpired, policyId, reloadKey, status]);

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <section className="page-heading page-heading--split">
          <div>
            <span className="eyebrow">理赔服务</span>
            <h1>理赔记录与进度</h1>
            <p>查看理赔案件的最新进度，获取对应保单的办理步骤、材料清单和注意事项。</p>
          </div>
          <Button icon={<SafetyCertificateOutlined />} size="large" onClick={() => navigate('/policies')}>
            从我的保单发起查询
          </Button>
        </section>

        <Alert
          className="claim-notice"
          type="info"
          showIcon
          message="本商城提供理赔信息指引，不直接受理、审核或支付理赔"
          description="实际理赔结果、材料要求和时效以承保公司的正式通知为准。"
        />

        {policyId ? (
          <Alert
            className="claim-filter-alert"
            type="info"
            showIcon
            message="当前仅展示所选保单的理赔记录"
            action={<Button size="small" onClick={() => navigate('/claims')}>查看全部理赔</Button>}
          />
        ) : null}

        <div className="filter-row">
          <Segmented<string> options={CLAIM_FILTERS} value={status} onChange={setStatus} />
          <Button
            icon={<DownloadOutlined />}
            href={CLAIM_APPLICATION_FORM_URL}
            target="_blank"
            rel="noreferrer"
          >
            理赔申请表
          </Button>
        </div>

        {loading ? (
          <LoadingCards count={3} />
        ) : error ? (
          <ErrorBlock
            title="理赔记录暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : claims.length === 0 ? (
          <EmptyBlock
            title={policyId || status !== 'all' ? '当前条件下没有理赔记录' : '还没有理赔记录'}
            description={policyId ? '这份保单下暂时没有查到理赔案件。' : '如需了解理赔如何办理，可以先从保单查看理赔指引。'}
            action={<Button type="primary" onClick={() => navigate('/policies')}>查看我的保单</Button>}
          />
        ) : (
          <div className="record-list">
            {claims.map((claim) => <ClaimCard claim={claim} key={claim.id} />)}
          </div>
        )}
      </main>
      <footer className="site-footer">本商城不直接受理、审核或支付理赔，具体以承保公司要求为准。</footer>
    </div>
  );
}

const PROGRESS_STAGES = [
  { status: 'submitted', title: '已提交', description: '提交理赔申请' },
  { status: 'reviewing', title: '审核中', description: '保险公司审核材料' },
  { status: 'approved', title: '已通过', description: '获得理赔结论' },
  { status: 'paid', title: '已支付', description: '赔款完成支付' },
];

function ClaimProgress({ status }: { status: string }) {
  const rejected = status === 'rejected';
  const currentIndex = Math.max(
    0,
    PROGRESS_STAGES.findIndex((stage) => stage.status === status),
  );
  const items = PROGRESS_STAGES.map((stage) => ({
    title: stage.title,
    description: stage.description,
  }));
  return (
    <div className="claim-progress">
      <Steps
        size="small"
        current={rejected ? 1 : currentIndex}
        status={rejected ? 'error' : status === 'paid' ? 'finish' : 'process'}
        items={items}
      />
    </div>
  );
}

function DetailRows({ label, value }: { label: string; value: string }) {
  return <div><dt>{label}</dt><dd>{value}</dd></div>;
}

export function ClaimDetailPage({
  claimId,
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ProtectedPageProps & { claimId: string }) {
  const [claim, setClaim] = useState<Claim | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    getClaim(claimId)
      .then((data) => {
        if (!ignore) setClaim(data);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(reason instanceof Error ? reason.message : '理赔详情加载失败');
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [claimId, onSessionExpired, reloadKey]);

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <div className="page-back-row">
          <BackButton fallback="/claims" label="返回理赔记录" />
        </div>

        {loading ? (
          <div className="surface-card detail-loading"><Skeleton active paragraph={{ rows: 10 }} /></div>
        ) : error ? (
          <ErrorBlock
            title="理赔详情暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : !claim ? (
          <EmptyBlock
            title="没有找到这条理赔记录"
            action={<Button onClick={() => navigate('/claims')}>返回理赔记录</Button>}
          />
        ) : (
          <>
            <section className="page-heading claim-detail-heading">
              <div>
                <div className="heading-inline-tags">
                  <ClaimStatusPill status={claim.status} />
                  <span className="claim-number">{claim.claim_number}</span>
                </div>
                <h1>{CLAIM_TYPE_LABELS[claim.claim_type] ?? claim.claim_type}</h1>
                <p>{claim.status_message || '暂无最新进度说明'}</p>
              </div>
              <div className="button-row">
                <Button
                  onClick={() => navigate(`/claims/guide/${encodeURIComponent(claim.policy_id)}`)}
                  icon={<FileTextOutlined />}
                >
                  理赔办理指引
                </Button>
                <Button onClick={() => navigate(`/policies/${encodeURIComponent(claim.policy_id)}`)}>
                  查看关联保单
                </Button>
              </div>
            </section>

            <section className="surface-card claim-progress-card">
              <div className="card-heading">
                <div>
                  <span className="eyebrow">处理进度</span>
                  <h2>当前：{CLAIM_STATUS_LABELS[claim.status] ?? claim.status}</h2>
                </div>
                <ClockCircleOutlined />
              </div>
              {claim.status === 'rejected' ? (
                <Alert
                  className="claim-rejected-alert"
                  type="error"
                  showIcon
                  message="本次理赔未通过"
                  description={claim.status_message || '如对结果有疑问，请以承保公司的正式通知和沟通渠道为准。'}
                />
              ) : (
                <ClaimProgress status={claim.status} />
              )}
            </section>

            <div className="claim-detail-grid">
              <section className="surface-card policy-info-card">
                <h2>理赔案件信息</h2>
                <dl className="info-list info-list--two">
                  <DetailRows label="案件号" value={claim.claim_number} />
                  <DetailRows label="理赔类型" value={CLAIM_TYPE_LABELS[claim.claim_type] ?? claim.claim_type} />
                  <DetailRows label="申请金额" value={claim.amount ? `¥${formatMoney(claim.amount, true)}` : '以审核结果为准'} />
                  <DetailRows label="当前状态" value={CLAIM_STATUS_LABELS[claim.status] ?? claim.status} />
                  <DetailRows label="提交时间" value={formatDateTime(claim.submitted_at)} />
                  <DetailRows label="进度更新时间" value={formatDateTime(claim.updated_at)} />
                  <DetailRows label="关联保单" value={claim.policy?.policy_number || claim.policy_id} />
                  <DetailRows label="保单 ID" value={claim.policy_id} />
                </dl>
              </section>

              <section className="surface-card policy-info-card">
                <h2>情况说明</h2>
                <p className="claim-detail-description">{claim.description || '未填写理赔情况说明。'}</p>
                <div className="claim-detail-policybox">
                  <span>关联保单</span>
                  <strong>{claim.policy?.policy_number || claim.policy_id}</strong>
                  <p>查看该保单的承保产品、保障期间和保障责任。</p>
                  <Button size="small" onClick={() => navigate(`/policies/${encodeURIComponent(claim.policy_id)}`)}>
                    查看保单详情
                  </Button>
                </div>
              </section>
            </div>

            <div className="policy-help-banner">
              <div>
                <strong>下一步需要准备什么？</strong>
                <p>按保单对应的理赔指引准备材料，理赔申请由承保公司正式受理。</p>
              </div>
              <Button
                type="primary"
                icon={<FileTextOutlined />}
                onClick={() => navigate(`/claims/guide/${encodeURIComponent(claim.policy_id)}`)}
              >
                查看理赔指引
              </Button>
            </div>
          </>
        )}
      </main>
      <footer className="site-footer">理赔进度与结果以承保公司正式通知为准，本平台不直接参与理赔审核。</footer>
    </div>
  );
}

export function ClaimGuidePage({
  policyId,
  session,
  onRequireAuth,
  onLogout,
  onSessionExpired,
}: ProtectedPageProps & { policyId: string }) {
  const [guide, setGuide] = useState<ClaimGuide | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    let ignore = false;
    setLoading(true);
    setError(null);
    getClaimGuide(policyId)
      .then((data) => {
        if (!ignore) setGuide(data);
      })
      .catch((reason) => {
        if (ignore) return;
        if (reason instanceof ApiError && reason.status === 401) onSessionExpired();
        else setError(reason instanceof Error ? reason.message : '理赔指引加载失败');
      })
      .finally(() => {
        if (!ignore) setLoading(false);
      });
    return () => {
      ignore = true;
    };
  }, [onSessionExpired, policyId, reloadKey]);

  const downloadUrl = guide?.download_uri || CLAIM_APPLICATION_FORM_URL;

  return (
    <div className="page-shell business-page">
      <SiteHeader session={session} onRequireAuth={onRequireAuth} onLogout={onLogout} />
      <main className="business-main">
        <div className="page-back-row">
          <BackButton fallback={`/policies/${encodeURIComponent(policyId)}`} label="返回保单" />
        </div>

        {loading ? (
          <div className="surface-card detail-loading"><Skeleton active paragraph={{ rows: 12 }} /></div>
        ) : error ? (
          <ErrorBlock
            title="理赔指引暂时无法加载"
            message={error}
            onRetry={() => setReloadKey((value) => value + 1)}
          />
        ) : !guide ? (
          <EmptyBlock
            title="没有找到这份保单的理赔指引"
            action={<Button onClick={() => navigate('/policies')}>返回我的保单</Button>}
          />
        ) : (
          <>
            <section className="guide-hero">
              <div>
                <span className="eyebrow">理赔办理指引</span>
                <h1>{guide.product_name}</h1>
                <p>按以下步骤准备并联系承保公司。商城会保留对应保单和条款上下文，方便你核对。</p>
              </div>
              <div className="guide-hero__actions">
                <Button
                  type="primary"
                  size="large"
                  icon={<DownloadOutlined />}
                  href={downloadUrl}
                  target="_blank"
                  rel="noreferrer"
                >
                  下载理赔申请表
                </Button>
                <Button size="large" onClick={() => navigate(`/policies/${encodeURIComponent(guide.policy_id)}`)}>
                  查看关联保单
                </Button>
              </div>
            </section>

            <div className="guide-layout">
              <div>
                <section className="surface-card guide-section">
                  <div className="section-title-row">
                    <div>
                      <span className="eyebrow">办理流程</span>
                      <h2>{guide.steps?.length ?? 0} 个步骤</h2>
                    </div>
                  </div>
                  <ol className="guide-steps">
                    {(guide.steps ?? []).map((step, index) => (
                      <li key={`${step.title}-${index}`}>
                        <span>{String(index + 1).padStart(2, '0')}</span>
                        <div>
                          <h3>{step.title}</h3>
                          <p>{step.description}</p>
                        </div>
                      </li>
                    ))}
                  </ol>
                </section>

                <section className="surface-card guide-section">
                  <div className="section-title-row">
                    <div>
                      <span className="eyebrow">材料清单</span>
                      <h2>申请前请准备</h2>
                    </div>
                    <FileTextOutlined />
                  </div>
                  <div className="materials-list">
                    {(guide.materials ?? []).map((material, index) => (
                      <div className="material-item" key={`${material.name}-${index}`}>
                        <div className="material-item__check">
                          {material.required ? <CheckCircleOutlined /> : <span />}
                        </div>
                        <div>
                          <strong>{material.name}</strong>
                          {material.remark ? <p>{material.remark}</p> : null}
                        </div>
                        <StatusPill tone={material.required ? 'warning' : 'neutral'}>
                          {material.required ? '必须提供' : '按需提供'}
                        </StatusPill>
                      </div>
                    ))}
                  </div>
                </section>
              </div>

              <aside>
                <section className="surface-card guide-notes-card">
                  <div className="guide-notes-card__title">
                    <WarningOutlined />
                    <h2>注意事项</h2>
                  </div>
                  <ul>
                    {(guide.notes ?? []).map((note) => <li key={note}>{note}</li>)}
                  </ul>
                </section>
                <section className="surface-card guide-contact-card">
                  <SafetyCertificateOutlined />
                  <h2>理赔由承保公司受理</h2>
                  <p>具体材料、时效和结论以承保公司要求为准。本商城不会通过本页面收取任何费用。</p>
                  <Button onClick={() => navigate(`/claims?policy_id=${encodeURIComponent(guide.policy_id)}`)}>
                    查看这份保单的理赔记录
                  </Button>
                </section>
              </aside>
            </div>
          </>
        )}
      </main>
      <footer className="site-footer">本商城不直接受理、审核或支付理赔，请以承保公司正式要求为准。</footer>
    </div>
  );
}
