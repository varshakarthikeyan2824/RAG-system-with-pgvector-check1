BEGIN;

CREATE TABLE service_tickets (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    tenant_id TEXT NOT NULL,
    created_by TEXT NOT NULL,

    description TEXT NOT NULL CHECK (
        length(trim(description)) BETWEEN 1 AND 500
    ),

    category TEXT NOT NULL CHECK (
        category IN (
            'no_water',
            'low_pressure',
            'water_leak',
            'water_quality',
            'billing',
            'other'
        )
    ),

    location TEXT NOT NULL CHECK (
        length(trim(location)) BETWEEN 1 AND 200
    ),

    status TEXT NOT NULL DEFAULT 'open',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT service_tickets_user_tenant_fkey
        FOREIGN KEY (created_by, tenant_id)
        REFERENCES users (user_id, tenant_id)
);

CREATE INDEX idx_service_tickets_tenant
ON service_tickets (tenant_id);

CREATE INDEX idx_service_tickets_creator
ON service_tickets (created_by, tenant_id);

COMMIT;
