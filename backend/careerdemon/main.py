"""FastAPI application entry point and local system diagnostics."""

from functools import lru_cache

from fastapi import FastAPI

from careerdemon import __version__
from careerdemon.config import get_settings
from careerdemon.models.budget import OpenAIBudgetLedger
from careerdemon.models.gateway import ModelGateway
from careerdemon.api.routes.applications import router as applications_router
from careerdemon.api.routes.jobs import router as jobs_router
from careerdemon.api.routes.profile import router as profile_router

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description="Local-first AI job discovery and application assistant.",
)
app.include_router(jobs_router)
app.include_router(profile_router)
app.include_router(applications_router)


@lru_cache
def get_model_gateway() -> ModelGateway:
    """Build the provider gateway once per application process."""
    return ModelGateway(settings)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Liveness endpoint; does not expose secrets or provider details."""
    return {"status": "ok", "service": settings.app_name, "version": __version__}


@app.get("/ready", tags=["system"])
async def ready() -> dict[str, str]:
    """Confirm configuration loaded; external providers are checked separately."""
    return {"status": "ready", "scope": "application_configuration"}


@app.get("/api/v1/system/models", tags=["system"])
async def model_status() -> dict:
    """Report configured model providers without making billable calls."""
    return get_model_gateway().status()


@app.get("/api/v1/system/budget", tags=["system"])
async def model_budget() -> dict:
    """Return local OpenAI spend/reservation totals and configured budget."""
    ledger = OpenAIBudgetLedger(settings.usage_ledger_path)
    summary = ledger.monthly_summary()
    committed = summary["spent_inr"] + summary["reserved_inr"]
    return {
        "provider": "openai",
        "configured": bool(settings.openai_api_key),
        **summary,
        "monthly_budget_inr": settings.openai_monthly_budget_inr,
        "warning_budget_inr": settings.openai_warning_budget_inr,
        "remaining_inr": round(max(0, settings.openai_monthly_budget_inr - committed), 4),
        "currency": "INR",
        "note": "Local estimate from token usage; provider billing is authoritative.",
    }
