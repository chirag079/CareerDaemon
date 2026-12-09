"""Application-facing model gateway."""

from careerdemon.config import Settings
from careerdemon.models.contracts import ModelRequest, ModelResponse
from careerdemon.models.providers import build_providers
from careerdemon.models.router import ModelRouter


class ModelGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.providers = build_providers(settings)
        self.router = ModelRouter()

    async def generate(self, request: ModelRequest) -> ModelResponse:
        return await self.router.generate(
            request,
            self.providers,
            groq_configured="groq" in self.providers,
            openai_configured="openai" in self.providers,
        )

    def status(self) -> dict[str, dict[str, str | bool]]:
        """Return configuration status without exposing credentials."""
        return {
            "ollama": {
                "configured": "ollama" in self.providers,
                "model": self.settings.ollama_model,
                "mode": "local",
            },
            "groq": {
                "configured": "groq" in self.providers,
                "model": self.settings.groq_model,
                "mode": "hosted",
            },
            "openai": {
                "configured": "openai" in self.providers,
                "model": self.settings.openai_model,
                "escalation_model": self.settings.openai_escalation_model,
                "mode": "hosted",
            },
        }
