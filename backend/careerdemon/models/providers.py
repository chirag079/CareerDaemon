"""LLM provider adapters for Ollama, Groq, and the OpenAI Responses API."""

from __future__ import annotations

from typing import Any

from openai import AsyncOpenAI

from careerdemon.config import Settings
from careerdemon.models.budget import OpenAIBudgetLedger, estimate_cost_inr
from careerdemon.models.contracts import ModelRequest, ModelResponse


class ChatCompletionsProvider:
    """Adapter for OpenAI-compatible chat-completions endpoints (Ollama and Groq)."""

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 90,
        use_max_completion_tokens: bool = False,
    ) -> None:
        self.name = name
        self.model = model
        self.use_max_completion_tokens = use_max_completion_tokens
        self.client = AsyncOpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=2,
        )

    async def generate(self, request: ModelRequest) -> ModelResponse:
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.user_prompt})

        token_limit = (
            {"max_completion_tokens": request.max_output_tokens}
            if self.use_max_completion_tokens
            else {"max_tokens": request.max_output_tokens}
        )
        result = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=request.temperature,
            **token_limit,
        )
        choice = result.choices[0] if result.choices else None
        content = choice.message.content if choice and choice.message else None
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError(f"{self.name} returned an empty response")

        usage = result.usage
        input_tokens = usage.prompt_tokens if usage else None
        output_tokens = usage.completion_tokens if usage else None
        return ModelResponse(
            content=content,
            provider=self.name,
            model=self.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )


class OpenAIResponsesProvider:
    """OpenAI Responses API adapter with a persistent monthly INR budget guard."""

    name = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        escalation_model: str,
        ledger: OpenAIBudgetLedger,
        settings: Settings,
        timeout_seconds: float = 90,
    ) -> None:
        self.model = model
        self.escalation_model = escalation_model
        self.ledger = ledger
        self.settings = settings
        self.client = AsyncOpenAI(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=2,
        )

    def _pricing(self, model: str) -> tuple[float, float]:
        if model == self.escalation_model:
            return (
                self.settings.openai_escalation_input_price_per_million_usd,
                self.settings.openai_escalation_output_price_per_million_usd,
            )
        return (
            self.settings.openai_input_price_per_million_usd,
            self.settings.openai_output_price_per_million_usd,
        )

    async def generate(self, request: ModelRequest) -> ModelResponse:
        model = self.escalation_model if request.high_reasoning else self.model
        input_price, output_price = self._pricing(model)
        estimated_input_tokens = max(
            1, (len(request.system_prompt) + len(request.user_prompt) + 2) // 3
        )
        estimated_cost = estimate_cost_inr(
            input_tokens=estimated_input_tokens,
            output_tokens=request.max_output_tokens,
            input_price_per_million_usd=input_price,
            output_price_per_million_usd=output_price,
            usd_to_inr=self.settings.usd_to_inr,
        )
        reservation_id = self.ledger.reserve(
            estimated_cost_inr=estimated_cost,
            monthly_budget_inr=self.settings.openai_monthly_budget_inr,
            model=model,
        )

        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "instructions": request.system_prompt or None,
                "input": request.user_prompt,
                "max_output_tokens": request.max_output_tokens,
            }
            # Reasoning models may reject sampling controls; omit temperature here.
            result = await self.client.responses.create(**kwargs)
            content = getattr(result, "output_text", None)
            if not isinstance(content, str) or not content.strip():
                raise RuntimeError("OpenAI returned an empty response")

            usage = getattr(result, "usage", None)
            input_tokens = getattr(usage, "input_tokens", None) if usage else None
            output_tokens = getattr(usage, "output_tokens", None) if usage else None
            actual_cost = estimate_cost_inr(
                input_tokens=input_tokens if input_tokens is not None else estimated_input_tokens,
                output_tokens=output_tokens if output_tokens is not None else request.max_output_tokens,
                input_price_per_million_usd=input_price,
                output_price_per_million_usd=output_price,
                usd_to_inr=self.settings.usd_to_inr,
            )
            self.ledger.settle(reservation_id, actual_cost_inr=actual_cost)
            return ModelResponse(
                content=content,
                provider=self.name,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_inr=actual_cost,
            )
        except Exception:
            self.ledger.release(reservation_id)
            raise


def build_providers(settings: Settings) -> dict[str, Any]:
    """Construct only providers whose required credentials/configuration are present."""
    providers: dict[str, Any] = {
        "ollama": ChatCompletionsProvider(
            name="ollama",
            base_url=settings.ollama_base_url,
            api_key=settings.ollama_api_key,
            model=settings.ollama_model,
        )
    }
    if settings.groq_api_key:
        providers["groq"] = ChatCompletionsProvider(
            name="groq",
            base_url=settings.groq_base_url,
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            use_max_completion_tokens=True,
        )
    if settings.openai_api_key:
        providers["openai"] = OpenAIResponsesProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            escalation_model=settings.openai_escalation_model,
            ledger=OpenAIBudgetLedger(settings.usage_ledger_path),
            settings=settings,
        )
    return providers
