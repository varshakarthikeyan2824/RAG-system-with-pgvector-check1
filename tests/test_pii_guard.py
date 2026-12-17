from types import SimpleNamespace

import httpx
import pytest

from src.pii_guard import PIIAnalysisError, redact_pii


def test_redacts_email(monkeypatch):
    monkeypatch.setattr("src.pii_guard._presidio_matches", lambda text: [])

    result = redact_pii("Contact alice@example.com for help.")

    assert result == "Contact [EMAIL_ADDRESS] for help."


def test_redacts_phone_number(monkeypatch):
    monkeypatch.setattr("src.pii_guard._presidio_matches", lambda text: [])

    result = redact_pii("Call +1 415 555 0132 for support.")

    assert result == "Call [PHONE_NUMBER] for support."


def test_redacts_person_name_using_presidio(monkeypatch):
    text = "Contact Alice Smith for help."
    start = text.index("Alice Smith")
    end = start + len("Alice Smith")

    monkeypatch.setattr(
        "src.pii_guard.get_settings",
        lambda: SimpleNamespace(presidio_analyzer_url="http://presidio-analyzer:3000"),
    )

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return [
                {
                    "start": start,
                    "end": end,
                    "entity_type": "PERSON",
                }
            ]

    monkeypatch.setattr(
        "src.pii_guard.httpx.post",
        lambda *args, **kwargs: FakeResponse(),
    )

    result = redact_pii(text)

    assert result == "Contact [PERSON] for help."


def test_empty_text_does_not_call_presidio(monkeypatch):
    def unexpected_call(text):
        raise AssertionError("Presidio should not be called for empty text")

    monkeypatch.setattr("src.pii_guard._presidio_matches", unexpected_call)

    assert redact_pii("") == ""


def test_rejects_non_string_input():
    with pytest.raises(TypeError):
        redact_pii(None)


def test_presidio_timeout_fails_closed(monkeypatch):
    monkeypatch.setattr(
        "src.pii_guard.get_settings",
        lambda: SimpleNamespace(presidio_analyzer_url="http://presidio-analyzer:3000"),
    )

    def timeout(*args, **kwargs):
        raise httpx.TimeoutException("Analyzer timed out")

    monkeypatch.setattr("src.pii_guard.httpx.post", timeout)

    with pytest.raises(PIIAnalysisError):
        redact_pii("Contact Alice Smith.")


def test_rejects_invalid_presidio_offsets(monkeypatch):
    monkeypatch.setattr(
        "src.pii_guard.get_settings",
        lambda: SimpleNamespace(presidio_analyzer_url="http://presidio-analyzer:3000"),
    )

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return [
                {
                    "start": 0,
                    "end": 500,
                    "entity_type": "PERSON",
                }
            ]

    monkeypatch.setattr(
        "src.pii_guard.httpx.post",
        lambda *args, **kwargs: FakeResponse(),
    )

    with pytest.raises(PIIAnalysisError):
        redact_pii("Contact Alice Smith.")
