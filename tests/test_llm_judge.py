from types import SimpleNamespace

import pytest

from src.llm_judge import judge_groundedness


class FakeGroqClient:
    def __init__(self, content):
        self.content = content
        self.calls = 0

        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self.create)
        )

    def create(self, **kwargs):
        self.calls += 1
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=self.content)
                )
            ]
        )


def test_judge_accepts_grounded_answer():
    client = FakeGroqClient(
        '{"grounded": true, "reason": "The context supports the answer."}'
    )

    result = judge_groundedness(
        "Which area has an outage?",
        "Area 62 has an outage.",
        "Area 62 has an active outage.",
        client=client,
    )

    assert result["grounded"] is True
    assert client.calls == 1


def test_judge_rejects_unsupported_answer():
    client = FakeGroqClient(
        '{"grounded": false, "reason": "The context does not support this claim."}'
    )

    result = judge_groundedness(
        "Which area has an outage?",
        "Area 99 has an outage.",
        "Area 62 has an active outage.",
        client=client,
    )

    assert result["grounded"] is False
    assert client.calls == 1


def test_judge_rejects_invalid_json():
    client = FakeGroqClient("Not JSON")

    with pytest.raises(ValueError):
        judge_groundedness("Question", "Answer", "Context", client=client)


def test_judge_rejects_invalid_grounded_value():
    client = FakeGroqClient(
        '{"grounded": "yes", "reason": "Invalid value."}'
    )

    with pytest.raises(ValueError):
        judge_groundedness("Question", "Answer", "Context", client=client)


def test_judge_rejects_missing_reason():
    client = FakeGroqClient('{"grounded": true}')

    with pytest.raises(ValueError):
        judge_groundedness("Question", "Answer", "Context", client=client)
