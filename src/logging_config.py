import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone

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

    def format(self, record):
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }

        # Include only explicitly approved audit fields.
        for field in self.AUDIT_FIELDS:
            if hasattr(record, field):
                log_data[field] = getattr(record, field)

        return json.dumps(log_data)


def setup_logging():
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)
