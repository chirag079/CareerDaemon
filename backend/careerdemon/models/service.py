"""Model orchestration service with bounded retries and provider fallback."""

import asyncio
from collections.abc import Mapping

from careerdemon.config import Settings
from careerdemon.models.contracts import ModelProvider, ModelRequest, ModelResponse
from careerdemon.models.errors import BudgetExceededError, TransientProviderError
from careerdemon.models.router import ModelRouter


class ModelService:
    """Route model tasks, retry transient failures, and fall back safely."""

    def __init__(
        self,
        settings: Settings,
        providers: Mapping[str, ModelProvider],
        router: ModelRouter | None = None,
    ) -> None:
        self.settings = settings
        self.providers = dict(providers)
        self.router = router or ModelRouter()

    async def generate(self, request: ModelRequest) -> ModelResponse:
        decision = self.router.route(
            request.task,
            groq_configured="groq" in self.providers,
            openai_configured="openai" in self.providers,
        )
        candidates = [decision.primary]
        if decision.fallback and decision.fallback not in candidates:
            candidates.append(decision.fallback)

        last_error: Exception | None = None
        for candidate_index, provider_name in enumerate(candidates):
            provider = self.providers.get(provider_name)
            if provider is None:
                continue

            for attempt in range(self.settings.model_max_retries + 1):
                try:
                    response = await provider.generate(request)
                    if candidate_index > 0:
                        response = response.model_copy(update={"fallback_used": True})
                    return response
                except BudgetExceededError as exc:
                    last_error = exc
                    break
                except TransientProviderError as exc:
                    last_error = exc
                    if attempt >= self.settings.model_max_retries:
                        break
                    delay = self.settings.model_retry_base_seconds * (2**attempt)
                    await asyncio.sleep(delay)

        if last_error:
            raise last_error
        raise RuntimeError(
            f"No configured provider could handle task '{request.task.value}'."
        )
