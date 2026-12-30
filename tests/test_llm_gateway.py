import json
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src import llm_gateway
from src.guardrails import GuardrailError


def make_settings(**overrides):
    values = {
        "llm_kill_switch": False,
        "llm_primary_model": "openai/gpt-oss-20b",
        "llm_fallback_model": "openai/gpt-oss-120b",
        "llm_simple_model": "qwen3:1.7b",
        "groq_api_key": SimpleNamespace(get_secret_value=lambda: "test-key"),
        "llm_primary_input_price": Decimal("0.17"),
        "llm_primary_cached_input_price": Decimal("0.09"),
        "llm_primary_output_price": Decimal("0.36"),
        "llm_fallback_input_price": Decimal("0.33"),
        "llm_fallback_cached_input_price": Decimal("0.17"),
        "llm_fallback_output_price": Decimal("0.71"),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_simple_question_uses_local_model(monkeypatch):
    settings = make_settings()
    finalized = {}

    monkeypatch.setattr(
        llm_gateway,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_check_input_token_limit",
        lambda *args, **kwargs: 10,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_reserve_budget",
        lambda *args: Decimal("0"),
    )
    monkeypatch.setattr(
        llm_gateway,
        "_call_ollama",
        lambda messages: ("Local answer", 20, 10),
    )
    monkeypatch.setattr(
        llm_gateway,
        "_finalize_request",
        lambda *args: finalized.update({"model": args[1], "attempts": args[2]}),
    )

    result = llm_gateway.generate_chat_completion(
        question="Status now?",
        messages=[],
        user_id="u_eng",
        tenant_id="water_company_A",
    )

    assert result == "Local answer"
    assert finalized["model"] == "qwen3:1.7b"
    assert finalized["attempts"][0]["input_tokens"] == 20
    assert finalized["attempts"][0]["output_tokens"] == 10
    assert finalized["attempts"][0]["cost_usd"] == "0"


def test_primary_failure_uses_fallback_model(monkeypatch):
    settings = make_settings()
    called_models = []
    finalized = {}

    class FakeCompletions:
        def create(self, **kwargs):
            called_models.append(kwargs["model"])

            if len(called_models) == 1:
                raise RuntimeError("Primary unavailable")

            return SimpleNamespace(
                usage=SimpleNamespace(
                    prompt_tokens=100,
                    completion_tokens=50,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=20),
                ),
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content="Fallback answer"))
                ],
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))

    monkeypatch.setattr(
        llm_gateway,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_check_input_token_limit",
        lambda *args, **kwargs: 10,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_reserve_budget",
        lambda *args: Decimal("0.50"),
    )
    monkeypatch.setattr(
        llm_gateway,
        "Groq",
        lambda **kwargs: fake_client,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_finalize_request",
        lambda *args: finalized.update({"model": args[1], "attempts": args[2]}),
    )
    monkeypatch.setattr(
        llm_gateway,
        "record_guardrail_event",
        lambda *args: None,
    )

    result = llm_gateway.generate_chat_completion(
        question="Explain why water pressure is decreasing",
        messages=[],
        user_id="u_eng",
        tenant_id="water_company_A",
    )

    assert result == "Fallback answer"
    assert called_models == [
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ]
    assert finalized["model"] == "openai/gpt-oss-120b"
    assert finalized["attempts"][0]["status"] == "failed"
    assert finalized["attempts"][1]["status"] == "completed"


def test_daily_budget_blocks_model_call(monkeypatch):
    settings = make_settings()
    monkeypatch.setattr(
        llm_gateway,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_check_input_token_limit",
        lambda *args, **kwargs: 10,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_reserve_budget",
        lambda *args: (_ for _ in ()).throw(
            GuardrailError("Daily LLM budget exceeded")
        ),
    )

    def unexpected_groq(**kwargs):
        raise AssertionError("Groq must not be called")

    monkeypatch.setattr(llm_gateway, "Groq", unexpected_groq)

    with pytest.raises(GuardrailError, match="Daily LLM budget"):
        llm_gateway.generate_chat_completion(
            question="Explain why water pressure is decreasing",
            messages=[],
            user_id="u_eng",
            tenant_id="water_company_A",
        )


def test_kill_switch_blocks_model_call(monkeypatch):
    settings = make_settings(llm_kill_switch=True)

    monkeypatch.setattr(
        llm_gateway,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        llm_gateway,
        "_check_input_token_limit",
        lambda *args, **kwargs: 10,
    )
    monkeypatch.setattr(
        llm_gateway,
        "record_guardrail_event",
        lambda *args: None,
    )

    def unexpected_reservation(*args):
        raise AssertionError("Budget must not be reserved")

    monkeypatch.setattr(
        llm_gateway,
        "_reserve_budget",
        unexpected_reservation,
    )

    with pytest.raises(GuardrailError, match="disabled"):
        llm_gateway.generate_chat_completion(
            question="Explain why water pressure is decreasing",
            messages=[],
            user_id="u_eng",
            tenant_id="water_company_A",
        )


def test_cached_tokens_are_included_in_cost_calculation():
    settings = make_settings()

    cost = llm_gateway._calculate_cost(
        settings,
        "openai/gpt-oss-20b",
        input_tokens=100,
        output_tokens=50,
        cached_tokens=20,
    )

    expected = (
        Decimal(80) * Decimal("0.17")
        + Decimal(20) * Decimal("0.09")
        + Decimal(50) * Decimal("0.36")
    ) / Decimal("1000000")

    assert cost == expected


def test_usage_values_include_cached_tokens():
    usage = SimpleNamespace(
        prompt_tokens=100,
        completion_tokens=50,
        prompt_tokens_details=SimpleNamespace(cached_tokens=20),
    )

    assert llm_gateway._usage_values(usage) == (100, 50, 20)


def test_input_token_limit_rejects_oversized_messages(monkeypatch):
    tokenizer = SimpleNamespace(
        apply_chat_template=lambda *args, **kwargs: list(
            range(llm_gateway.MAX_INPUT_TOKENS + 1)
        )
    )

    monkeypatch.setattr(
        llm_gateway,
        "_load_tokenizer",
        lambda model: tokenizer,
    )
    monkeypatch.setattr(
        llm_gateway,
        "record_guardrail_event",
        lambda *args: None,
    )

    with pytest.raises(GuardrailError, match="8000-token limit"):
        llm_gateway._check_input_token_limit(
            messages=[],
            simple=False,
            tenant_id="water_company_A",
        )


def test_input_token_limit_accepts_valid_messages(monkeypatch):
    tokenizer = SimpleNamespace(
        apply_chat_template=lambda *args, **kwargs: list(range(100))
    )

    monkeypatch.setattr(
        llm_gateway,
        "_load_tokenizer",
        lambda model: tokenizer,
    )

    result = llm_gateway._check_input_token_limit(
        messages=[],
        simple=True,
        tenant_id="water_company_A",
    )

    assert result == 100


def test_tokenizer_failure_blocks_request(monkeypatch):
    monkeypatch.setattr(
        llm_gateway,
        "_load_tokenizer",
        lambda model: (_ for _ in ()).throw(RuntimeError("Tokenizer error")),
    )
    monkeypatch.setattr(
        llm_gateway,
        "record_guardrail_event",
        lambda *args: None,
    )

    with pytest.raises(GuardrailError, match="Unable to validate"):
        llm_gateway._check_input_token_limit(
            messages=[],
            simple=False,
            tenant_id="water_company_A",
        )


def test_ollama_receives_output_token_limit(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "message": {"content": "Local answer"},
                    "prompt_eval_count": 20,
                    "eval_count": 10,
                }
            ).encode()

    def fake_urlopen(request, timeout):
        captured["payload"] = json.loads(request.data.decode())
        captured["timeout"] = timeout
        return FakeResponse()

    settings = make_settings(ollama_chat_url="http://localhost:11434/api/chat")

    monkeypatch.setattr(
        llm_gateway,
        "get_settings",
        lambda: settings,
    )
    monkeypatch.setattr(
        llm_gateway,
        "urlopen",
        fake_urlopen,
    )

    result = llm_gateway._call_ollama(messages=[{"role": "user", "content": "Test"}])

    assert captured["payload"]["options"]["num_predict"] == (
        llm_gateway.MAX_OUTPUT_TOKENS
    )
    assert captured["timeout"] == 60
    assert result == ("Local answer", 20, 10)
