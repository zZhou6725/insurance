-- Add the human-readable claim progress message required by the claims API.

ALTER TABLE claims
    ADD COLUMN IF NOT EXISTS status_message TEXT;

UPDATE claims
SET status_message = CASE status
    WHEN 'submitted' THEN '理赔申请已提交，等待保险公司受理。'
    WHEN 'reviewing' THEN '保险公司正在审核材料，可能要求补充资料。'
    WHEN 'approved' THEN '理赔申请已通过审核，等待赔付处理。'
    WHEN 'rejected' THEN '理赔申请未通过，请以保险公司的正式通知为准。'
    WHEN 'paid' THEN '理赔款已支付，请注意查收。'
    ELSE '理赔进度以保险公司的正式通知为准。'
END
WHERE status_message IS NULL OR status_message = '';

COMMENT ON COLUMN claims.status_message IS '理赔当前进度的可读说明';
