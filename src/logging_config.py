import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone

from src.pii_guard import PIIAnalysisError, redact_pii

request_id_var = ContextVar("request_id", default=None)


class JSONFormatter(logging.Formatter):
    AUDIT_FIELDS = (
        "user_id",
        "tenant_id",
        "role",
        "data_type",
        "source",
        "area_id",
        "limit",
        "outcome",
        "row_count",
    )

    @staticmethod
    def _safe_message(record):
        try:
            return redact_pii(record.getMessage())
        except PIIAnalysisError:
            return "[LOG MESSAGE REDACTED: PII ANALYSIS UNAVAILABLE]"

    @staticmethod
    def _safe_audit_value(value):
        if not isinstance(value, str):
            return value

        try:
            return redact_pii(value)
        except PIIAnalysisError:
            return "[AUDIT VALUE REDACTED: PII ANALYSIS UNAVAILABLE]"

    def format(self, record):
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": self._safe_message(record),
            "request_id": request_id_var.get(),
        }

        # Include only explicitly approved audit fields.
        for field in self.AUDIT_FIELDS:
            if hasattr(record, field):
                log_data[field] = self._safe_audit_value(getattr(record, field))

        return json.dumps(log_data)


def setup_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)

    # Prevent Presidio HTTP client logs from re-entering the PII formatter.
    for logger_name in ("httpx", "httpcore"):
        client_logger = logging.getLogger(logger_name)
        client_logger.addHandler(logging.NullHandler())
        client_logger.propagate = False
