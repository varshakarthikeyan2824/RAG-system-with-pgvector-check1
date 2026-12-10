CREATE TABLE service_tickets (
    id SERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    created_by TEXT NOT NULL REFERENCES users(user_id),
    description TEXT NOT NULL,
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
    location TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'in_progress', 'closed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_service_tickets_tenant
ON service_tickets(tenant_id);

CREATE INDEX idx_service_tickets_created_by
ON service_tickets(created_by);
