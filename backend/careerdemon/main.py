"""FastAPI application entry point."""

from dataclasses import asdict
from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException

from careerdemon import __version__
from careerdemon.config import Settings, get_settings
from careerdemon.database.health import check_database_connection
from careerdemon.models.budget import BudgetLedger
from careerdemon.models.contracts import ModelRequest, ModelResponse
from careerdemon.models.providers import build_providers
from careerdemon.models.service import ModelService

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description="Local-first AI job discovery and application assistant.",
)


@lru_cache
def get_model_runtime() -> tuple[ModelService, BudgetLedger, dict[str, Any]]:
    """Construct model providers and the persistent spend ledger once per process."""
    runtime_settings: Settings = get_settings()
    ledger = BudgetLedger(
        runtime_settings.model_usage_db_path,
        monthly_budget_inr=runtime_settings.openai_monthly_budget_inr,
        warning_budget_inr=runtime_settings.openai_warning_budget_inr,
        timezone=runtime_settings.app_timezone,
    )
    providers = build_providers(runtime_settings, ledger)
    service = ModelService(runtime_settings, providers)
    return service, ledger, providers


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic liveness endpoint; does not expose secrets or provider details."""
    return {"status": "ok", "service": settings.app_name, "version": __version__}


@app.get("/ready", tags=["system"])
async def ready() -> dict[str, str]:
    """Report that the API process is ready; external providers are checked separately."""
    return {"status": "ready"}


@app.get("/api/v1/system/database", tags=["system"])
async def database_status() -> dict[str, Any]:
    """Check PostgreSQL connectivity without exposing connection credentials."""
    connected, error_type = check_database_connection()
    if connected:
        return {"status": "connected", "database": "postgresql"}
    return {"status": "unavailable", "error_type": error_type}


@app.get("/api/v1/system/providers", tags=["system"])
async def provider_status() -> dict[str, Any]:
    """List configured model providers without exposing credentials."""
    _, _, providers = get_model_runtime()
    return {
        "default_provider": "ollama",
        "providers": [
            {
                "name": name,
                "configured": True,
                "model": getattr(provider, "model", "unknown"),
            }
            for name, provider in providers.items()
        ],
    }


@app.get("/api/v1/system/openai-budget", tags=["system"])
async def openai_budget() -> dict[str, Any]:
    """Return the current month's OpenAI spend, reservations and remaining budget."""
    _, ledger, _ = get_model_runtime()
    return asdict(ledger.summary())


@app.post("/api/v1/models/generate", response_model=ModelResponse, tags=["models"])
async def generate_model_response(request: ModelRequest) -> ModelResponse:
    """Run a task through the configured model router.

    Keep the API bound to localhost. This endpoint intentionally has no user auth yet.
    """
    service, _, _ = get_model_runtime()
    try:
        return await service.generate(request)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
