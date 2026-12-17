import csv
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from src.config import get_settings

CSV_PATH = Path(__file__).resolve().parents[1] / "data" / "orders_export.csv"

EXPECTED_COLUMNS = [
    "order_id",
    "customer_name",
    "customer_email",
    "phone",
    "country",
    "order_date",
    "amount",
    "status",
    "notes",
]

VALID_STATUSES = {
    "pending",
    "paid",
    "shipped",
    "cancelled",
    "refunded",
}

EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)

AMOUNT_PATTERN = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")

DATE_FORMATS = (
    (re.compile(r"^\d{4}-\d{2}-\d{2}$"), "%Y-%m-%d"),
    (re.compile(r"^\d{2}/\d{2}/\d{4}$"), "%d/%m/%Y"),
    (re.compile(r"^\d{2} [A-Za-z]{3} \d{4}$"), "%d %b %Y"),
)

REJECTION_REASONS = (
    "missing_order_id",
    "invalid_email",
    "invalid_order_date",
    "invalid_amount",
    "invalid_status",
)


def parse_order_date(value: str):
    """Accept only the three specified date formats."""
    for pattern, date_format in DATE_FORMATS:
        if pattern.fullmatch(value):
            try:
                return datetime.strptime(value, date_format).date()
            except ValueError:
                return None

    return None


def parse_amount(value: str):
    """Remove permitted currency symbols, spaces and commas."""
    cleaned = re.sub(r"[$€£,\s]", "", value)

    if not AMOUNT_PATTERN.fullmatch(cleaned):
        return None

    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        return None

    if not amount.is_finite() or amount < 0:
        return None

    return amount


def mask_rejected_row(row: dict[str, str]) -> dict[str, str]:
    """Mask personal contact information before storing rejected data."""
    masked = dict(row)

    if masked.get("customer_email"):
        masked["customer_email"] = "[REDACTED]"

    if masked.get("phone"):
        masked["phone"] = "[REDACTED]"

    return masked


def validate_row(row: dict[str, str]):
    """Validate in the exact order specified by the task."""

    # 1. Order ID must be present.
    order_id = row["order_id"].upper()
    if not order_id:
        return None, "missing_order_id"

    # 2. Email must be valid.
    email = row["customer_email"]
    if not EMAIL_PATTERN.fullmatch(email):
        return None, "invalid_email"

    # 3. Order date must use an accepted format and be a real date.
    order_date = parse_order_date(row["order_date"])
    if order_date is None:
        return None, "invalid_order_date"

    # 4. Amount must be numeric and non-negative.
    amount = parse_amount(row["amount"])
    if amount is None:
        return None, "invalid_amount"

    # 5. Status must be one of the accepted values.
    status = row["status"].lower()
    if status not in VALID_STATUSES:
        return None, "invalid_status"

    valid_order = {
        "order_id": order_id,
        "customer_name": row["customer_name"] or None,
        "customer_email": email,
        "phone": row["phone"] or None,
        "country": row["country"] or None,
        "order_date": order_date,
        "amount": amount,
        "status": status,
        "notes": row["notes"] or None,
    }

    return valid_order, None


def main():
    if not CSV_PATH.is_file():
        raise FileNotFoundError("Order CSV file was not found.")

    settings = get_settings()

    counts = Counter()
    rejection_counts = Counter()

    with CSV_PATH.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        reader = csv.DictReader(csv_file)

        if reader.fieldnames != EXPECTED_COLUMNS:
            raise ValueError("CSV headers do not match the expected columns.")

        with psycopg.connect(settings.database_url) as conn:
            with conn.cursor() as cur:
                for raw_row in reader:
                    counts["read"] += 1
                    line_number = reader.line_num

                    # Trim all input values before validation.
                    row = {
                        key: (value or "").strip()
                        for key, value in raw_row.items()
                        if key is not None
                    }

                    order, reason = validate_row(row)

                    if reason:
                        rejection_counts[reason] += 1

                        # Mask before inserting anything into the database.
                        masked_row = mask_rejected_row(row)

                        cur.execute(
                            """
                            INSERT INTO rejected_rows (
                                file_line_number,
                                reason,
                                masked_row
                            )
                            VALUES (%s, %s, %s)
                            ON CONFLICT (file_line_number) DO NOTHING
                            """,
                            (
                                line_number,
                                reason,
                                Jsonb(masked_row),
                            ),
                        )

                        continue

                    cur.execute(
                        """
                        INSERT INTO orders (
                            order_id,
                            customer_name,
                            customer_email,
                            phone,
                            country,
                            order_date,
                            amount,
                            status,
                            notes
                        )
                        VALUES (
                            %(order_id)s,
                            %(customer_name)s,
                            %(customer_email)s,
                            %(phone)s,
                            %(country)s,
                            %(order_date)s,
                            %(amount)s,
                            %(status)s,
                            %(notes)s
                        )
                        ON CONFLICT (order_id) DO NOTHING
                        RETURNING order_id
                        """,
                        order,
                    )

                    if cur.fetchone():
                        counts["loaded"] += 1
                    else:
                        counts["duplicate"] += 1

    # Print aggregate counts only. Never print raw rows or personal data.
    print(f"Read: {counts['read']}")
    print(f"Loaded: {counts['loaded']}")
    print(f"Duplicate: {counts['duplicate']}")
    print(f"Rejected: {sum(rejection_counts.values())}")

    print("Rejections by reason:")
    for reason in REJECTION_REASONS:
        print(f"  {reason}: {rejection_counts[reason]}")


if __name__ == "__main__":
    main()
