"""Typed application settings loaded from environment variables."""

import ipaddress
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Secrets are read from environment variables, never source files."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "CareerDaemon"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    cors_allowed_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    app_port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"

    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_api_key: str = "ollama"
    ollama_model: str = "qwen3:8b"
    ollama_embedding_model: str = "nomic-embed-text"

    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_reasoning_effort: str = "medium"
    openai_api_key: str | None = None
    openai_model: str = "gpt-6-luna"

    database_url: str = "postgresql+psycopg://careerdemon:change_me@localhost:5432/careerdemon"
    database_echo: bool = False
    database_pool_size: int = Field(default=5, ge=1, le=20)
    database_max_overflow: int = Field(default=10, ge=0, le=50)

    openai_monthly_budget_inr: float = Field(default=1000, ge=0)
    openai_warning_budget_inr: float = Field(default=700, ge=0)
    openai_input_usd_per_million: float = Field(default=0.10, ge=0)
    openai_output_usd_per_million: float = Field(default=0.50, ge=0)
    usd_to_inr: float = Field(default=90, gt=0)
    model_usage_db_path: str = "data/model_usage.sqlite3"

    model_max_retries: int = Field(default=2, ge=0, le=5)
    model_retry_base_seconds: float = Field(default=1.0, gt=0, le=30)
    model_request_timeout_seconds: float = Field(default=90, gt=0, le=600)

    app_timezone: str = "Asia/Kolkata"
    morning_search_time: str = "08:00"
    evening_search_time: str = "18:00"

    target_countries: str = "India"
    international_work_mode: str = "remote"
    india_work_modes: str = "onsite,hybrid,remote"
    max_jobs_per_run: int = Field(default=80, ge=1, le=500)
    require_human_approval: bool = True

    @field_validator("app_host")
    @classmethod
    def validate_app_host(cls, value: str) -> str:
        if value.lower() == "localhost":
            return value
        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ValueError(
                "CareerDaemon must bind to localhost or a loopback IP address"
            ) from exc
        if not address.is_loopback:
            raise ValueError("CareerDaemon must bind to localhost or a loopback IP address")
        return value
    @field_validator("groq_reasoning_effort")
    @classmethod
    def validate_groq_reasoning_effort(cls, value: str) -> str:
        if value not in {"low", "medium", "high"}:
            raise ValueError("Groq GPT-OSS reasoning effort must be low, medium, or high")
        return value

    @field_validator("app_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown IANA timezone: {value}") from exc
        return value

    @field_validator("morning_search_time", "evening_search_time")
    @classmethod
    def validate_hhmm(cls, value: str) -> str:
        try:
            hour, minute = value.split(":", maxsplit=1)
            if not (0 <= int(hour) <= 23 and 0 <= int(minute) <= 59):
                raise ValueError
        except (ValueError, TypeError) as exc:
            raise ValueError("Time must use 24-hour HH:MM format") from exc
        return value

    @model_validator(mode="after")
    def validate_budget_thresholds(self) -> "Settings":
        if self.openai_warning_budget_inr > self.openai_monthly_budget_inr:
            raise ValueError("OpenAI warning budget cannot exceed monthly budget")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached settings for the current process."""
    return Settings()
