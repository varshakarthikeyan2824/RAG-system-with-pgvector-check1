from decimal import Decimal
from functools import lru_cache
from uuid import uuid4

import httpx
import psycopg
from groq import Groq
from psycopg.types.json import Jsonb
from transformers import AutoTokenizer

from src.config import get_settings
from src.guardrails import GuardrailError, record_guardrail_event

MAX_INPUT_TOKENS = 8000
MAX_OUTPUT_TOKENS = 512
MILLION = Decimal("1000000")

TOKENIZER_MODELS = {
    "groq": "openai/gpt-oss-20b",
    "ollama": "Qwen/Qwen3-1.7B",
}

TOKENIZER_REVISIONS = {
    "openai/gpt-oss-20b": "6cee5e81ee83917806bbde320786a8fb61efebee",
    "Qwen/Qwen3-1.7B": "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e",
}


@lru_cache(maxsize=2)
def _load_tokenizer(model_name):
    return AutoTokenizer.from_pretrained(
        model_name,
        revision=TOKENIZER_REVISIONS[model_name],
    )


def _check_input_token_limit(messages, simple, tenant_id):
    tokenizer_name = TOKENIZER_MODELS["ollama"] if simple else TOKENIZER_MODELS["groq"]

    try:
        tokenizer = _load_tokenizer(tokenizer_name)
        token_ids = tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
        )
        input_tokens = len(token_ids)
    except Exception as exc:
        record_guardrail_event(
            "input_token_check",
            tenant_id,
            "failed",
        )
        raise GuardrailError(
            "Unable to validate input tokens; request blocked"
        ) from exc

    if input_tokens > MAX_INPUT_TOKENS:
        record_guardrail_event(
            "input_token_limit",
            tenant_id,
            "blocked",
        )
        raise GuardrailError(f"Input exceeds the {MAX_INPUT_TOKENS}-token limit")

    return input_tokens


def is_simple_question(question):
    """Route short, straightforward questions to local Qwen."""
    words = question.strip().split()

    complex_terms = {
        "why",
        "how",
        "compare",
        "explain",
        "summarize",
        "summary",
        "detailed",
        "difference",
        "steps",
    }

    return len(words) <= 10 and not any(
        word.lower().strip("?,.!") in complex_terms for word in words
    )


def _check_kill_switch(tenant_id):
    settings = get_settings()

    if settings.llm_kill_switch:
        record_guardrail_event("kill_switch", tenant_id, "blocked")
        raise GuardrailError("LLM service is disabled")


def _model_prices(settings, model):
    if model == settings.llm_primary_model:
        return (
            settings.llm_primary_input_price,
            settings.llm_primary_cached_input_price,
            settings.llm_primary_output_price,
        )

    return (
        settings.llm_fallback_input_price,
        settings.llm_fallback_cached_input_price,
        settings.llm_fallback_output_price,
    )


def _maximum_model_cost(settings, model):
    input_price, _, output_price = _model_prices(settings, model)

    return (
        Decimal(MAX_INPUT_TOKENS) * input_price
        + Decimal(MAX_OUTPUT_TOKENS) * output_price
    ) / MILLION


def _reserve_budget(user_id, tenant_id, request_id, simple):
    """Reserve the maximum possible paid-call cost for this request."""
    settings = get_settings()

    if not user_id:
        if settings.app_env == "production":
            raise GuardrailError("Authenticated user required for LLM budget")

        # Preserve direct development/test calls without an authenticated user.
        return Decimal("0")

    reserve = Decimal("0")

    if not simple:
        reserve = _maximum_model_cost(
            settings, settings.llm_primary_model
        ) + _maximum_model_cost(settings, settings.llm_fallback_model)

    blocked = False

    with psycopg.connect(settings.database_url) as conn:
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (user_id,),
        )

        row = conn.execute(
            """
            SELECT
                COALESCE(SUM(actual_cost_usd), 0)
                + COALESCE(SUM(reserved_cost_usd), 0)
            FROM llm_request_costs
            WHERE user_id = %s
              AND created_at >= (
                  date_trunc('day', NOW() AT TIME ZONE 'UTC')
                  AT TIME ZONE 'UTC'
              )
              AND created_at < (
                  (date_trunc('day', NOW() AT TIME ZONE 'UTC') + INTERVAL '1 day')
                  AT TIME ZONE 'UTC'
              )
            """,
            (user_id,),
        ).fetchone()

        spent = Decimal(str(row[0]))
        budget = settings.llm_daily_budget_usd

        if spent >= budget or spent + reserve > budget:
            conn.execute(
                """
                INSERT INTO guardrail_audit (event_type, tenant_id, outcome)
                VALUES ('llm_budget', %s, 'blocked')
                """,
                (tenant_id,),
            )
            blocked = True
        else:
            conn.execute(
                """
                INSERT INTO llm_request_costs (
                    request_id,
                    user_id,
                    tenant_id,
                    model,
                    reserved_cost_usd
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    request_id,
                    user_id,
                    tenant_id,
                    settings.llm_primary_model
                    if not simple
                    else settings.llm_simple_model,
                    reserve,
                ),
            )

    if blocked:
        raise GuardrailError("Daily LLM budget exceeded")

    return reserve


def _usage_values(usage):
    if usage is None:
        return 0, 0, 0

    input_tokens = getattr(usage, "prompt_tokens", 0) or 0
    output_tokens = getattr(usage, "completion_tokens", 0) or 0

    details = getattr(usage, "prompt_tokens_details", None)
    cached_tokens = getattr(details, "cached_tokens", 0) or 0

    return input_tokens, output_tokens, cached_tokens


def _calculate_cost(settings, model, input_tokens, output_tokens, cached_tokens):
    normal_price, cached_price, output_price = _model_prices(settings, model)

    normal_input_tokens = max(input_tokens - cached_tokens, 0)

    return (
        Decimal(normal_input_tokens) * normal_price
        + Decimal(cached_tokens) * cached_price
        + Decimal(output_tokens) * output_price
    ) / MILLION


def _finalize_request(
    request_id,
    model,
    attempts,
    status,
):
    if request_id is None:
        return

    settings = get_settings()

    total_input = sum(item["input_tokens"] for item in attempts)
    total_output = sum(item["output_tokens"] for item in attempts)
    total_cached = sum(item["cached_tokens"] for item in attempts)
    total_cost = sum(
        (Decimal(str(item["cost_usd"])) for item in attempts),
        Decimal("0"),
    )
    with psycopg.connect(settings.database_url) as conn:
        conn.execute(
            """
            UPDATE llm_request_costs
            SET model = %s,
                status = %s,
                input_tokens = %s,
                output_tokens = %s,
                cached_input_tokens = %s,
                actual_cost_usd = %s,
                reserved_cost_usd = 0,
                attempts = %s,
                completed_at = NOW()
            WHERE request_id = %s
            """,
            (
                model,
                status,
                total_input,
                total_output,
                total_cached,
                total_cost,
                Jsonb(attempts),
                request_id,
            ),
        )


def _call_ollama(messages):
    settings = get_settings()

    response = httpx.post(
        settings.ollama_chat_url,
        json={
            "model": settings.llm_simple_model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {
                "num_predict": MAX_OUTPUT_TOKENS,
            },
        },
        timeout=60,
    )
    response.raise_for_status()
    result = response.json()

    return (
        result["message"]["content"].strip(),
        result.get("prompt_eval_count", 0),
        result.get("eval_count", 0),
    )


def generate_chat_completion(
    question,
    messages,
    user_id,
    tenant_id,
):
    """Generate a response through the centralized LLM gateway."""
    settings = get_settings()
    simple = is_simple_question(question)
    request_id = uuid4() if user_id else None

    _check_kill_switch(tenant_id)
    _check_input_token_limit(
        messages=messages,
        simple=simple,
        tenant_id=tenant_id,
    )
    _reserve_budget(
        user_id,
        tenant_id,
        request_id,
        simple,
    )

    if simple:
        try:
            _check_kill_switch(tenant_id)
            content, input_tokens, output_tokens = _call_ollama(messages)

        except Exception:
            if request_id:
                _finalize_request(
                    request_id,
                    settings.llm_simple_model,
                    [],
                    "failed",
                )
            raise

        attempts = [
            {
                "model": settings.llm_simple_model,
                "status": "completed",
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cached_tokens": 0,
                "cost_usd": "0",
            }
        ]

        _finalize_request(
            request_id,
            settings.llm_simple_model,
            attempts,
            "completed",
        )

        return content

    try:
        client = Groq(api_key=settings.groq_api_key.get_secret_value())
    except Exception:
        _finalize_request(
            request_id,
            settings.llm_primary_model,
            [],
            "failed",
        )
        raise

    attempts = []
    models = [
        settings.llm_primary_model,
        settings.llm_fallback_model,
    ]

    last_error = None

    for model in models:
        try:
            _check_kill_switch(tenant_id)
        except GuardrailError:
            _finalize_request(
                request_id,
                model,
                attempts,
                "failed",
            )
            raise

        # Only provider errors should trigger model failover.
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0,
                max_completion_tokens=MAX_OUTPUT_TOKENS,
            )
        except Exception as exc:
            last_error = exc
            attempts.append(
                {
                    "model": model,
                    "status": "failed",
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "cached_tokens": 0,
                    "cost_usd": "0",
                }
            )
            continue

        # Accounting failures must not trigger another model call.
        input_tokens, output_tokens, cached_tokens = _usage_values(response.usage)

        cost = _calculate_cost(
            settings,
            model,
            input_tokens,
            output_tokens,
            cached_tokens,
        )

        attempts.append(
            {
                "model": model,
                "status": "completed",
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cached_tokens": cached_tokens,
                "cost_usd": str(cost),
            }
        )

        _finalize_request(
            request_id,
            model,
            attempts,
            "completed",
        )

        record_guardrail_event(
            "llm_cost",
            tenant_id,
            "completed",
        )

        return response.choices[0].message.content.strip()

    _finalize_request(
        request_id,
        models[-1],
        attempts,
        "failed",
    )

    raise last_error
