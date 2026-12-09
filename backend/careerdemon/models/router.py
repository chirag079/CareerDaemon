"""Task-based model routing policy and provider fallback orchestration."""

from dataclasses import dataclass
from typing import Mapping

from careerdemon.models.contracts import ModelProvider, ModelRequest, ModelResponse, TaskType


@dataclass(frozen=True)
class RoutingDecision:
    primary: str
    fallback: str | None
    reason: str


class ModelRouter:
    """Select an inference tier; local inference remains the routine default."""

    GROQ_TASKS = {TaskType.COMPLEX_REASONING, TaskType.APPLICATION_ANSWER}
    OPENAI_TASKS = {TaskType.CRITICAL_REVIEW}

    def route(
        self,
        task: TaskType,
        *,
        groq_configured: bool,
        openai_configured: bool,
        high_reasoning: bool = False,
    ) -> RoutingDecision:
        if task in self.OPENAI_TASKS and openai_configured:
            return RoutingDecision(
                "openai",
                "groq" if groq_configured else "ollama",
                "Critical review is routed to the configured OpenAI model.",
            )
        if high_reasoning and groq_configured:
            return RoutingDecision(
                "groq", "ollama", "High-reasoning task routed to hosted reasoning."
            )
        if task in self.GROQ_TASKS and groq_configured:
            return RoutingDecision("groq", "ollama", "Complex task routed to Groq.")
        if task == TaskType.RESUME_REWRITE and groq_configured:
            return RoutingDecision("groq", "ollama", "Resume rewriting uses hosted reasoning.")
        return RoutingDecision("ollama", None, "Local-first default.")

    async def generate(
        self,
        request: ModelRequest,
        providers: Mapping[str, ModelProvider],
        *,
        groq_configured: bool,
        openai_configured: bool,
    ) -> ModelResponse:
        """Generate with a selected provider, falling back only to configured alternatives."""
        decision = self.route(
            request.task,
            groq_configured=groq_configured,
            openai_configured=openai_configured,
            high_reasoning=request.high_reasoning,
        )
        candidates = [decision.primary]
        if decision.fallback:
            candidates.append(decision.fallback)

        errors: list[str] = []
        for index, provider_name in enumerate(candidates):
            provider = providers.get(provider_name)
            if provider is None:
                errors.append(f"{provider_name}: provider is not configured")
                continue
            try:
                response = await provider.generate(request)
                response.fallback_used = index > 0
                return response
            except Exception as exc:  # Provider failures must not crash a discovery batch.
                errors.append(f"{provider_name}: {type(exc).__name__}: {exc}")

        raise RuntimeError("All model providers failed: " + " | ".join(errors))
