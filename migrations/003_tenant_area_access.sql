BEGIN;

-- 1. Add tenant ownership to operational records.
ALTER TABLE outage_reports
ADD COLUMN tenant_id TEXT;

ALTER TABLE areas
ADD COLUMN tenant_id TEXT;

ALTER TABLE crews
ADD COLUMN tenant_id TEXT;

-- 2. Backfill existing records using their existing relationships.
UPDATE outage_reports
SET tenant_id = 'water_company_A';

UPDATE areas AS a
SET tenant_id = o.tenant_id
FROM outage_reports AS o
WHERE a.parent_id = o.id;

UPDATE crews AS c
SET tenant_id = a.tenant_id
FROM areas AS a
WHERE c.parent_id = a.id;

-- 3. Require tenant ownership for all future records.
ALTER TABLE outage_reports
ALTER COLUMN tenant_id SET NOT NULL;

ALTER TABLE areas
ALTER COLUMN tenant_id SET NOT NULL;

ALTER TABLE crews
ALTER COLUMN tenant_id SET NOT NULL;

-- 4. Add unique keys for tenant-aware foreign keys.
ALTER TABLE users
ADD CONSTRAINT users_user_tenant_unique
UNIQUE (user_id, tenant_id);

ALTER TABLE outage_reports
ADD CONSTRAINT outage_reports_id_tenant_unique
UNIQUE (id, tenant_id);

ALTER TABLE areas
ADD CONSTRAINT areas_id_tenant_unique
UNIQUE (id, tenant_id);

-- 5. Replace old relationships with tenant-aware relationships.
ALTER TABLE areas
DROP CONSTRAINT areas_parent_id_fkey;

ALTER TABLE areas
ADD CONSTRAINT areas_parent_tenant_fkey
FOREIGN KEY (parent_id, tenant_id)
REFERENCES outage_reports (id, tenant_id);

ALTER TABLE crews
DROP CONSTRAINT crews_parent_id_fkey;

ALTER TABLE crews
ADD CONSTRAINT crews_parent_tenant_fkey
FOREIGN KEY (parent_id, tenant_id)
REFERENCES areas (id, tenant_id);

-- 6. Create user-to-area assignments.
CREATE TABLE user_area_assignments (
    user_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    area_id INTEGER NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    PRIMARY KEY (user_id, area_id),

    CONSTRAINT assignment_user_tenant_fkey
        FOREIGN KEY (user_id, tenant_id)
        REFERENCES users (user_id, tenant_id),

    CONSTRAINT assignment_area_tenant_fkey
        FOREIGN KEY (area_id, tenant_id)
        REFERENCES areas (id, tenant_id)
);

-- 7. Add indexes for authorization lookups.
CREATE INDEX idx_assignments_tenant_area
ON user_area_assignments (tenant_id, area_id);
CREATE INDEX idx_outage_reports_tenant
ON outage_reports (tenant_id);

CREATE INDEX idx_areas_tenant
ON areas (tenant_id);

CREATE INDEX idx_crews_tenant
ON crews (tenant_id);

-- 8. Insert synthetic assignments for local testing.
INSERT INTO user_area_assignments (user_id, tenant_id, area_id)
SELECT 'u_cust', 'water_company_A', id
FROM areas
WHERE id BETWEEN 1 AND 40;

INSERT INTO user_area_assignments (user_id, tenant_id, area_id)
SELECT 'u_eng', 'water_company_A', id
FROM areas
WHERE id BETWEEN 41 AND 80;

COMMIT;
