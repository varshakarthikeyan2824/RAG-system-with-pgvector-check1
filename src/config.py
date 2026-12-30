from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    database_url: str
    groq_api_key: SecretStr
    session_secret_key: SecretStr
    service_api_key: SecretStr
    ollama_embed_url: str = "http://localhost:11434/api/embed"
    presidio_analyzer_url: str = "http://localhost:3000"
    mcp_server_url: str = "http://mcp:8001/mcp"
    llm_kill_switch: bool = False
    ollama_chat_url: str = "http://host.docker.internal:11434/api/chat"

    llm_primary_model: str = "openai/gpt-oss-20b"
    llm_fallback_model: str = "openai/gpt-oss-120b"
    llm_simple_model: str = "qwen3:1.7b"

    llm_daily_budget_usd: Decimal = Decimal("0.50")

    llm_primary_input_price: Decimal = Decimal("0.17")
    llm_primary_cached_input_price: Decimal = Decimal("0.09")
    llm_primary_output_price: Decimal = Decimal("0.36")

    llm_fallback_input_price: Decimal = Decimal("0.33")
    llm_fallback_cached_input_price: Decimal = Decimal("0.17")
    llm_fallback_output_price: Decimal = Decimal("0.71")
    # Microsoft Entra ID settings
    entra_tenant_id: str | None = None
    entra_client_id: str | None = None
    entra_client_secret: SecretStr | None = None
    entra_redirect_uri: str | None = None
    entra_api_audience: str | None = None
    entra_api_scope: str | None = None

    # Snowflake read-only service identity
    snowflake_account: str | None = None
    snowflake_user: str | None = None
    snowflake_role: str | None = None
    snowflake_warehouse: str | None = None
    snowflake_database: str | None = None
    snowflake_schema: str | None = None
    snowflake_private_key_file: str | None = None
    snowflake_private_key_passphrase: SecretStr | None = None

    # Databricks OAuth M2M service identity
    databricks_host: str | None = None
    databricks_client_id: str | None = None
    databricks_client_secret: SecretStr | None = None
    databricks_http_path: str | None = None

    @property
    def entra_authority(self) -> str | None:
        if not self.entra_tenant_id:
            return None
        return f"https://login.microsoftonline.com/{self.entra_tenant_id}"

    app_env: Literal["development", "production", "test"] = "development"
    dev_test_user_id: str | None = None

    @model_validator(mode="after")
    def check_production_secrets(self):
        if self.app_env == "production":
            for name in ("service_api_key", "session_secret_key"):
                value = getattr(self, name).get_secret_value()
                if len(value) < 32 or value.startswith("replace-with"):
                    raise ValueError(
                        f"{name} must be a random value of at least 32 characters "
                        "in production"
                    )
        return self

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    cors_allowed_origins: str = ""

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError("CORS_ALLOWED_ORIGINS must list exact origins, not '*'")
        return origins


@lru_cache
def get_settings() -> Settings:
    return Settings()
