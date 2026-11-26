from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_name: str = "Signalbase"
    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/ai_visibility"
    redis_url: str = "redis://localhost:6379/0"
    frontend_url: str = "http://localhost:3000"
    cors_origins: str | None = None
    auth_secret: str = ""
    secure_cookies: bool = False
    trust_render_client_ip: bool = False
    session_hours: int = Field(168, ge=1, le=720)
    queue_mode: Literal["celery", "inline"] = "celery"

    dataforseo_login: str = ""
    dataforseo_password: str = ""
    dataforseo_enabled: bool = True
    dataforseo_chatgpt_model: str = ""
    dataforseo_claude_model: str = ""
    dataforseo_gemini_model: str = ""
    openai_api_key: str = ""
    openai_model: str = ""
    openai_enabled: bool = True
    enable_paid_api_calls: bool = False
    enable_scheduled_monitoring: bool = False
    enable_public_free_checker: bool = False
    enable_public_paid_checker: bool = False
    public_checker_daily_api_spend_usd: float = Field(0, ge=0, le=100)
    public_checker_task_ceiling_usd: float = Field(0.004, gt=0, le=1)
    turnstile_site_key: str = ""
    turnstile_secret_key: str = ""
    enable_live_provider_tests: bool = False
    enforce_customer_credits: bool = True
    exchange_rate_provider: Literal["frankfurter", "manual"] = "frankfurter"
    exchange_rate_refresh_hours: int = Field(24, ge=6, le=168)
    manual_payment_currencies: str = "USD"
    payments_enabled: bool = False
    payment_gateway_origin: str = ""
    payment_gateway_member_id: str = ""
    payment_gateway_signing_key: str = ""
    payment_gateway_route_type: str = ""
    payment_gateway_auth_token: str = ""
    payment_gateway_currencies: str = "USD,EUR"
    payment_gateway_card_brand: str = "VISA"
    payment_gateway_mode: str = "CC"
    payment_public_api_url: str = ""

    # Integer microdollars avoid rounding errors in budget transactions.
    max_daily_api_spend_usd: float = Field(5, ge=0)
    max_monthly_api_spend_usd: float = Field(50, ge=0)
    max_prompts_per_project: int = Field(100, ge=1, le=1000)
    max_concurrent_api_requests: int = Field(5, ge=1, le=5)
    model_ceiling_usd: float = Field(0, ge=0)
    scraper_ceiling_usd: float = Field(0.0012, ge=0)
    keyword_ceiling_usd: float = Field(0, ge=0)
    mentions_ceiling_usd: float = Field(0, ge=0)
    openai_ceiling_usd: float = Field(0, ge=0)
    api_request_timeout_seconds: int = Field(120, ge=5, le=180)
    api_max_retries: int = Field(2, ge=0, le=5)
    report_cache_ttl_hours: int = Field(24, ge=1, le=168)

    default_location: str = "India"
    default_language: str = "en"
    crawler_max_pages: int = Field(25, ge=1, le=100)
    crawler_max_depth: int = Field(3, ge=0, le=5)
    crawler_timeout_seconds: int = Field(15, ge=2, le=60)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    contact_email: str = ""
    data_retention_days: int = Field(365, ge=30)
    log_level: str = "INFO"

    @property
    def origins(self) -> list[str]:
        origins = self.frontend_url if self.cors_origins is None else self.cors_origins
        return [origin.strip().rstrip("/") for origin in origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_deployment(self):
        if "*" in self.origins:
            raise ValueError("CORS must use explicit origins")
        if self.app_env == "production":
            if not self.secure_cookies or len(self.auth_secret) < 32 or not self.frontend_url.startswith("https://"):
                raise ValueError("Production requires HTTPS, secure cookies, and a strong AUTH_SECRET")
            if not self.database_url.startswith("postgresql") or self.queue_mode != "celery":
                raise ValueError("Production requires PostgreSQL and Celery")
        if bool(self.smtp_host) != bool(self.smtp_from_email):
            raise ValueError("SMTP_HOST and SMTP_FROM_EMAIL must be configured together")
        if bool(self.turnstile_site_key) != bool(self.turnstile_secret_key):
            raise ValueError("Configure both Turnstile keys together")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
