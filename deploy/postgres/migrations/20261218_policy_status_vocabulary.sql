-- Align policy status names with the public API contract.
-- Existing terminated policies become cancelled before the check constraint is replaced.

UPDATE policies
SET status = 'cancelled',
    updated_at = CURRENT_TIMESTAMP
WHERE status = 'terminated';

ALTER TABLE policies DROP CONSTRAINT IF EXISTS chk_policies_status;

ALTER TABLE policies
    ADD CONSTRAINT chk_policies_status
    CHECK (status IN ('pending', 'active', 'expired', 'cancelled'));
