
BEGIN;

CREATE TABLE guardrail_audit (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_type TEXT NOT NULL,
    tenant_id TEXT,
    outcome TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_guardrail_audit_created_at
ON guardrail_audit (created_at);

CREATE OR REPLACE FUNCTION prevent_guardrail_audit_changes()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'Guardrail audit records are append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER guardrail_audit_no_update
BEFORE UPDATE OR DELETE ON guardrail_audit
FOR EACH ROW
EXECUTE FUNCTION prevent_guardrail_audit_changes();

CREATE TRIGGER guardrail_audit_no_truncate
BEFORE TRUNCATE ON guardrail_audit
FOR EACH STATEMENT
EXECUTE FUNCTION prevent_guardrail_audit_changes();

REVOKE UPDATE, DELETE, TRUNCATE
ON guardrail_audit FROM PUBLIC;

COMMIT;
