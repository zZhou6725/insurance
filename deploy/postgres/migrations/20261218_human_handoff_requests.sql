CREATE TABLE IF NOT EXISTS human_handoff_requests (
    id UUID PRIMARY KEY,
    user_id BIGINT NOT NULL,
    thread_id UUID,
    user_message TEXT NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_human_handoff_status
        CHECK (status IN ('pending', 'in_progress', 'completed', 'cancelled'))
);

CREATE INDEX IF NOT EXISTS idx_human_handoff_user_created
    ON human_handoff_requests(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_human_handoff_status_created
    ON human_handoff_requests(status, created_at DESC);

COMMENT ON TABLE human_handoff_requests IS '用户转人工客服请求记录';
COMMENT ON COLUMN human_handoff_requests.user_id IS '提交请求的用户 ID';
COMMENT ON COLUMN human_handoff_requests.thread_id IS '发起请求的会话 ID';
COMMENT ON COLUMN human_handoff_requests.user_message IS '触发转人工的用户消息';
COMMENT ON COLUMN human_handoff_requests.status IS '处理状态：pending/in_progress/completed/cancelled';
