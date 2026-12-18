-- Add fields required by the insurance plan list/detail contracts.
-- Safe to run against an existing database multiple times.

ALTER TABLE insurance_plans
    ADD COLUMN IF NOT EXISTS budget_note TEXT,
    ADD COLUMN IF NOT EXISTS version INT NOT NULL DEFAULT 1;

ALTER TABLE insurance_plan_items
    ADD COLUMN IF NOT EXISTS category VARCHAR(50);

COMMENT ON COLUMN insurance_plans.budget_note IS '方案预算说明';
COMMENT ON COLUMN insurance_plans.version IS '方案版本号，从 1 开始递增';
COMMENT ON COLUMN insurance_plan_items.category IS '方案项险种；历史数据为空时可从产品分类补齐';
