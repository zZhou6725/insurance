-- Link each teaching policy to the insurance plan item that generated it.
-- One plan item can generate at most one policy, making repeated mark-insured requests idempotent.

ALTER TABLE policies
    ADD COLUMN IF NOT EXISTS plan_item_id UUID
        REFERENCES insurance_plan_items(id) ON DELETE SET NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uk_policies_plan_item_id
    ON policies(plan_item_id)
    WHERE plan_item_id IS NOT NULL;

COMMENT ON COLUMN policies.plan_item_id IS '生成该保单的保险方案项；教学投保幂等关联';
