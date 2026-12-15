BEGIN;

-- Store temporary Microsoft sign-in flows.
CREATE TABLE IF NOT EXISTS entra_auth_flows (
    state TEXT PRIMARY KEY,
    flow_data JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_entra_auth_flows_expires_at
ON entra_auth_flows (expires_at);

-- Link a local application user to their Microsoft identity.
CREATE TABLE IF NOT EXISTS entra_identities (
    entra_tenant_id TEXT NOT NULL,
    entra_object_id TEXT NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (entra_tenant_id, entra_object_id),
    UNIQUE (user_id)
);

COMMIT;
