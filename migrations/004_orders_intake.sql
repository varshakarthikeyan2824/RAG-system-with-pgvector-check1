BEGIN;

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_name TEXT,
    customer_email TEXT NOT NULL,
    phone TEXT,
    country TEXT,
    order_date DATE NOT NULL,
    amount NUMERIC NOT NULL CHECK (amount >= 0),
    status TEXT NOT NULL CHECK (
        status IN (
            'pending',
            'paid',
            'shipped',
            'cancelled',
            'refunded'
        )
    ),
    notes TEXT
);

CREATE TABLE IF NOT EXISTS rejected_rows (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    file_line_number INTEGER NOT NULL UNIQUE,
    reason TEXT NOT NULL,
    masked_row JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;
