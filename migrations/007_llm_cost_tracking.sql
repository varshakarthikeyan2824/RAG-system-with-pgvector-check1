BEGIN;

CREATE TABLE IF NOT EXISTS llm_request_costs (
    request_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    user_id TEXT NOT NULL
        REFERENCES users(user_id) ON DELETE CASCADE,

    tenant_id TEXT NOT NULL,
    model TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'reserved'
        CHECK (status IN ('reserved', 'completed', 'failed')),

    input_tokens INTEGER NOT NULL DEFAULT 0
        CHECK (input_tokens >= 0),

    output_tokens INTEGER NOT NULL DEFAULT 0
        CHECK (output_tokens >= 0),

    cached_input_tokens INTEGER NOT NULL DEFAULT 0
        CHECK (cached_input_tokens >= 0),

    reserved_cost_usd NUMERIC(14, 8) NOT NULL
        CHECK (reserved_cost_usd >= 0),

    actual_cost_usd NUMERIC(14, 8)
        CHECK (actual_cost_usd IS NULL OR actual_cost_usd >= 0),

    attempts JSONB NOT NULL DEFAULT '[]'::jsonb,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_llm_costs_user_day
ON llm_request_costs (user_id, created_at);

CREATE INDEX IF NOT EXISTS idx_llm_costs_tenant_day
ON llm_request_costs (tenant_id, created_at);

COMMIT;
