import threading
import time
from collections import defaultdict, deque

import psycopg

from src.config import get_settings

# Configurable limits for the LLM guard layer.
QUOTA_LIMIT = 100
QUOTA_WINDOW_SECONDS = 3600

CIRCUIT_FAILURE_THRESHOLD = 5
CIRCUIT_COOLDOWN_SECONDS = 30

_lock = threading.Lock()
_request_hits: defaultdict[str, deque[float]] = defaultdict(deque)

_failure_count = 0
_circuit_open_until = 0.0


class GuardrailError(Exception):
    """Raised when an LLM guardrail blocks a request."""


def record_guardrail_event(event_type, tenant_id, outcome):
    """Append a guardrail event without storing user input or PII."""
    settings = get_settings()

    with psycopg.connect(settings.database_url) as conn:
        conn.execute(
            """
            INSERT INTO guardrail_audit (event_type, tenant_id, outcome)
            VALUES (%s, %s, %s)
            """,
            (event_type, tenant_id, outcome),
        )


def check_quota(tenant_id):
    """Allow a bounded number of LLM requests per tenant."""
    now = time.monotonic()
    blocked = False

    with _lock:
        hits = _request_hits[tenant_id]

        while hits and hits[0] <= now - QUOTA_WINDOW_SECONDS:
            hits.popleft()

        if len(hits) >= QUOTA_LIMIT:
            blocked = True
        else:
            hits.append(now)

    if blocked:
        record_guardrail_event("quota", tenant_id, "blocked")
        raise GuardrailError("Request quota exceeded")


def check_circuit_breaker(tenant_id=None):
    """Block requests while the circuit breaker is open."""
    with _lock:
        blocked = time.monotonic() < _circuit_open_until

    if blocked:
        record_guardrail_event("circuit_breaker", tenant_id, "blocked")
        raise GuardrailError("LLM service temporarily unavailable")


def record_llm_success():
    """Reset consecutive failures after a successful LLM call."""
    global _failure_count, _circuit_open_until

    with _lock:
        _failure_count = 0
        _circuit_open_until = 0.0


def record_llm_failure():
    """Open the circuit after repeated LLM failures."""
    global _failure_count, _circuit_open_until

    with _lock:
        _failure_count += 1

        if _failure_count >= CIRCUIT_FAILURE_THRESHOLD:
            _circuit_open_until = time.monotonic() + CIRCUIT_COOLDOWN_SECONDS
