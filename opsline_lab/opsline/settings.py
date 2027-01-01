"""Load settings from environment variables, with defaults."""

import math
import os
from dataclasses import dataclass


class SettingsError(ValueError):
    """An environment variable has a value that cannot be used."""


@dataclass(frozen=True)
class Settings:
    service_name: str = "opsline"
    max_retries: int = 3  # tries again after the first call fails
    backoff_base_s: float = 0.5  # wait before the first retry; doubles each time
    backoff_cap_s: float = 8.0  # longest single wait
    request_timeout_s: float = 2.0
    user_budget_usd: float = 5.0
    price_per_1k_tokens_usd: float = 0.002
    active_version: str = "v1"
    log_level: str = "INFO"


_NUMBER_FIELDS = {
    "max_retries": int,
    "backoff_base_s": float,
    "backoff_cap_s": float,
    "request_timeout_s": float,
    "user_budget_usd": float,
    "price_per_1k_tokens_usd": float,
}
_TEXT_FIELDS = ("service_name", "active_version", "log_level")


def load_settings(env=None):
    """Build Settings from `env` (default: os.environ). Missing names use defaults."""
    env = os.environ if env is None else env
    values = {}
    for name, convert in _NUMBER_FIELDS.items():
        key = "OPSLINE_" + name.upper()
        raw = env.get(key)
        if raw is None:
            continue
        try:
            values[name] = convert(raw)
        except ValueError as error:
            raise SettingsError(f"{key} must be a number, got {raw!r}") from error
        if not math.isfinite(values[name]):
            raise SettingsError(f"{key} must be a finite number, got {raw!r}")
        if values[name] < 0:
            raise SettingsError(f"{key} must not be negative")
    for name in _TEXT_FIELDS:
        raw = env.get("OPSLINE_" + name.upper())
        if raw is not None:
            values[name] = raw.strip()
    return Settings(**values)
