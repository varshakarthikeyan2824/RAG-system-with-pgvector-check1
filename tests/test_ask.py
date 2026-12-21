from types import SimpleNamespace

from src import ask


def test_pii_is_redacted_before_retrieval_and_groq(monkeypatch):
    captured = {}

    # Use the real regex redactor, but mock the Presidio service.
    monkeypatch.setattr(
        "src.pii_guard._presidio_matches",
        lambda text: [],
    )

    def fake_search_documents(**kwargs):
        captured["retrieval_question"] = kwargs["question"]

        return [
            (
                1,
                "Contact bob@example.com or call +1 415 555 0132.",
                "reports/alice@example.com.txt",
                0.10,
            )
        ]

    monkeypatch.setattr(
        ask,
        "search_documents",
        fake_search_documents,
    )

    class FakeGroq:
        def __init__(self, api_key):
            captured["api_key"] = api_key
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        def create(self, **kwargs):
            captured["messages"] = kwargs["messages"]

            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="Contact charlie@example.com.")
                    )
                ]
            )

    monkeypatch.setattr(ask, "Groq", FakeGroq)

    monkeypatch.setattr(
        ask,
        "get_settings",
        lambda: SimpleNamespace(
            groq_api_key=SimpleNamespace(get_secret_value=lambda: "test-key")
        ),
    )

    result = ask.generate_answer_with_citations(
        question="Who should I contact at alice@example.com?",
        tenant_id="water_company_A",
        user_role="engineer",
    )

    # Verify the question was redacted before retrieval.
    assert "alice@example.com" not in captured["retrieval_question"]
    assert "[EMAIL_ADDRESS]" in captured["retrieval_question"]

    # Verify raw personal information never reached Groq.
    groq_messages = str(captured["messages"])

    assert "alice@example.com" not in groq_messages
    assert "bob@example.com" not in groq_messages
    assert "+1 415 555 0132" not in groq_messages
    assert "[EMAIL_ADDRESS]" in groq_messages
    assert "[PHONE_NUMBER]" in groq_messages

    # Verify returned citations are redacted.
    citations = str(result["citations"])

    assert "bob@example.com" not in citations
    assert "alice@example.com" not in citations

    # Verify the generated answer is redacted.
    assert result["answer"] == "Contact [EMAIL_ADDRESS]."
