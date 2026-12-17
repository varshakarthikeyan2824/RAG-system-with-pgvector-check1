from scripts.load_orders import (
    mask_rejected_row,
    parse_amount,
    parse_order_date,
    validate_row,
)
from src.config import get_settings


def valid_row():
    return {
        "order_id": "ord-101",
        "customer_name": "Synthetic Customer",
        "customer_email": "customer@example.com",
        "phone": "9876543210",
        "country": "India",
        "order_date": "2025-03-05",
        "amount": "1,250.50",
        "status": "PAID",
        "notes": "Synthetic test order",
    }


def test_accepted_date_formats():
    assert str(parse_order_date("2025-03-05")) == "2025-03-05"
    assert str(parse_order_date("05/03/2025")) == "2025-03-05"
    assert str(parse_order_date("18 Sep 2025")) == "2025-09-18"


def test_reject_invalid_or_unsupported_dates():
    assert parse_order_date("31/02/2025") is None
    assert parse_order_date("2025/03/05") is None
    assert parse_order_date("March 5, 2025") is None


def test_amount_parsing():
    assert parse_amount("$1,250.50") == 1250.50
    assert parse_amount("€ 0") == 0
    assert parse_amount("£ 1,000") == 1000
    assert parse_amount("-10") is None
    assert parse_amount("abc") is None


def test_validation_normalizes_order_id_and_status():
    order, reason = validate_row(valid_row())

    assert reason is None
    assert order["order_id"] == "ORD-101"
    assert order["status"] == "paid"


def test_validation_uses_first_failure_in_required_order():
    row = valid_row()
    row["order_id"] = ""
    row["customer_email"] = "invalid"
    row["order_date"] = "not-a-date"
    row["amount"] = "invalid"
    row["status"] = "unknown"

    _, reason = validate_row(row)
    assert reason == "missing_order_id"

    row["order_id"] = "ORD-101"
    _, reason = validate_row(row)
    assert reason == "invalid_email"

    row["customer_email"] = "customer@example.com"
    _, reason = validate_row(row)
    assert reason == "invalid_order_date"

    row["order_date"] = "2025-03-05"
    _, reason = validate_row(row)
    assert reason == "invalid_amount"

    row["amount"] = "100"
    _, reason = validate_row(row)
    assert reason == "invalid_status"


def test_rejected_row_masks_email_and_phone():
    row = valid_row()

    masked = mask_rejected_row(row)

    assert masked["customer_email"] == "[REDACTED]"
    assert masked["phone"] == "[REDACTED]"
    assert masked["customer_name"] == "Synthetic Customer"
    assert row["customer_email"] == "customer@example.com"


def test_loader_uses_configured_database_settings():
    assert get_settings().database_url
