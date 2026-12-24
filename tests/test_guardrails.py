import pytest

from src import guardrails


@pytest.fixture(autouse=True)
def reset_guardrails():
    guardrails._request_hits.clear()
    guardrails._failure_count = 0
    guardrails._circuit_open_until = 0.0
    yield
    guardrails._request_hits.clear()
    guardrails._failure_count = 0
    guardrails._circuit_open_until = 0.0


def test_quota_blocks_requests_after_limit(monkeypatch):
    monkeypatch.setattr(guardrails, "QUOTA_LIMIT", 2)

    guardrails.check_quota("tenant_A")
    guardrails.check_quota("tenant_A")

    with pytest.raises(guardrails.GuardrailError, match="quota"):
        guardrails.check_quota("tenant_A")


def test_quota_is_separate_for_each_tenant():
    guardrails.check_quota("tenant_A")
    guardrails.check_quota("tenant_B")


def test_circuit_opens_after_failure_threshold(monkeypatch):
    monkeypatch.setattr(guardrails, "CIRCUIT_FAILURE_THRESHOLD", 2)

    guardrails.record_llm_failure()
    guardrails.record_llm_failure()

    with pytest.raises(guardrails.GuardrailError, match="unavailable"):
        guardrails.check_circuit_breaker()


def test_circuit_allows_requests_after_cooldown(monkeypatch):
    monkeypatch.setattr(guardrails, "CIRCUIT_FAILURE_THRESHOLD", 1)
    monkeypatch.setattr(guardrails, "CIRCUIT_COOLDOWN_SECONDS", 0)

    guardrails.record_llm_failure()

    guardrails.check_circuit_breaker()


def test_success_resets_circuit_failures(monkeypatch):
    monkeypatch.setattr(guardrails, "CIRCUIT_FAILURE_THRESHOLD", 2)

    guardrails.record_llm_failure()
    guardrails.record_llm_success()
    guardrails.record_llm_failure()

    guardrails.check_circuit_breaker()


def test_runaway_loop_is_contained_by_quota(monkeypatch):
    monkeypatch.setattr(guardrails, "QUOTA_LIMIT", 3)

    audit_events = []
    monkeypatch.setattr(
        guardrails,
        "record_guardrail_event",
        lambda event_type, tenant_id, outcome: audit_events.append(
            (event_type, tenant_id, outcome)
        ),
    )

    allowed = 0
    blocked = 0

    for _ in range(10):
        try:
            guardrails.check_quota("tenant_A")
            allowed += 1
        except guardrails.GuardrailError:
            blocked += 1

    assert allowed == 3
    assert blocked == 7
    assert len(audit_events) == 7
    assert all(event[0] == "quota" for event in audit_events)
    assert all(event[2] == "blocked" for event in audit_events)
