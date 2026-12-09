"""FastAPI application entry point."""

from fastapi import FastAPI

from careerdemon import __version__
from careerdemon.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description="Local-first AI job discovery and application assistant.",
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic liveness endpoint; does not expose secrets or provider details."""
    return {"status": "ok", "service": settings.app_name, "version": __version__}


@app.get("/ready", tags=["system"])
async def ready() -> dict[str, str]:
    """Initial readiness endpoint. Dependency checks will be added with their adapters."""
    return {"status": "ready"}
