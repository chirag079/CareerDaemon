"""Async model-provider adapters for Ollama, Groq and OpenAI."""

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    InternalServerError,
    RateLimitError,
)

from careerdemon.config import Settings
from careerdemon.models.budget import BudgetLedger
from careerdemon.models.contracts import ModelProvider, ModelRequest, ModelResponse
from careerdemon.models.errors import ProviderConfigurationError, TransientProviderError


def _translate_provider_error(exc: Exception, provider: str) -> Exception:
    """Translate SDK errors into retryable or non-retryable application errors."""
    if isinstance(
        exc,
        (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError),
    ):
        return TransientProviderError(f"{provider} temporary failure: {exc}")
    if isinstance(exc, APIStatusError):
        if exc.status_code == 429 or exc.status_code >= 500:
            return TransientProviderError(f"{provider} HTTP {exc.status_code}: {exc}")
        return ProviderConfigurationError(f"{provider} HTTP {exc.status_code}: {exc}")
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return TransientProviderError(f"{provider} connection failure: {exc}")
    return exc


def _chat_messages(request: ModelRequest) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    if request.system_prompt:
        messages.append({"role": "system", "content": request.system_prompt})
    messages.append({"role": "user", "content": request.user_prompt})
    return messages


class OllamaProvider:
    """Local model provider using Ollama's OpenAI-compatible chat endpoint."""

    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        self.model = settings.ollama_model
        self.client = AsyncOpenAI(
            base_url=settings.ollama_base_url,
            api_key=settings.ollama_api_key,
            timeout=settings.model_request_timeout_seconds,
            max_retries=0,
        )

    async def generate(self, request: ModelRequest) -> ModelResponse:
        try:
            # GPT-OSS on Groq recommends placing instructions in the user message.
            prompt_parts = []
            if request.system_prompt:
                prompt_parts.append(f"Instructions:\n{request.system_prompt}")
            prompt_parts.append(f"Task:\n{request.user_prompt}")
            result = await self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": "\n\n".join(prompt_parts)}],
                temperature=0.6,
                max_completion_tokens=request.max_output_tokens,
                reasoning_effort=self.reasoning_effort,
                include_reasoning=False,
            )
        except Exception as exc:
            translated = _translate_provider_error(exc, self.name)
            if translated is exc:
                raise
            raise translated from exc

        choice = result.choices[0] if result.choices else None
        content = choice.message.content if choice and choice.message else None
        if not content:
            raise ProviderConfigurationError("Ollama returned an empty model response.")

        usage = result.usage
        return ModelResponse(
            content=content,
            provider=self.name,
            model=self.model,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
        )


class GroqProvider:
    """Groq-hosted GPT-OSS provider through its OpenAI-compatible endpoint."""

    name = "groq"

    def __init__(self, settings: Settings) -> None:
        if not settings.groq_api_key:
            raise ValueError("GROQ_API_KEY is required to initialize GroqProvider.")
        self.model = settings.groq_model
        self.reasoning_effort = settings.groq_reasoning_effort
        self.client = AsyncOpenAI(
            base_url=settings.groq_base_url,
            api_key=settings.groq_api_key,
            timeout=settings.model_request_timeout_seconds,
            max_retries=0,
        )

    async def generate(self, request: ModelRequest) -> ModelResponse:
        try:
            result = await self.client.chat.completions.create(
                model=self.model,
                messages=_chat_messages(request),
                temperature=request.temperature,
                max_tokens=request.max_output_tokens,
            )
        except Exception as exc:
            translated = _translate_provider_error(exc, self.name)
            if translated is exc:
                raise
            raise translated from exc

        choice = result.choices[0] if result.choices else None
        content = choice.message.content if choice and choice.message else None
        if not content:
            raise ProviderConfigurationError("Groq returned an empty model response.")

        usage = result.usage
        return ModelResponse(
            content=content,
            provider=self.name,
            model=self.model,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
        )


class OpenAIProvider:
    """OpenAI Responses API adapter with a persistent pre-request budget reservation."""

    name = "openai"

    def __init__(self, settings: Settings, budget_ledger: BudgetLedger) -> None:
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required to initialize OpenAIProvider.")
        self.model = settings.openai_model
        self.input_usd_per_million = settings.openai_input_usd_per_million
        self.output_usd_per_million = settings.openai_output_usd_per_million
        self.usd_to_inr = settings.usd_to_inr
        self.ledger = budget_ledger
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.model_request_timeout_seconds,
            max_retries=0,
        )

    def _cost_inr(self, input_tokens: int, output_tokens: int) -> float:
        usd = (
            input_tokens * self.input_usd_per_million
            + output_tokens * self.output_usd_per_million
        ) / 1_000_000
        return usd * self.usd_to_inr

    async def generate(self, request: ModelRequest) -> ModelResponse:
        prompt = f"{request.system_prompt}\n{request.user_prompt}"
        # UTF-8 bytes conservatively bound token count for the text-only prompts used here.
        estimated_input_tokens = max(1, len(prompt.encode("utf-8")))
        maximum_cost = self._cost_inr(
            estimated_input_tokens, request.max_output_tokens
        )
        reservation_id = self.ledger.reserve(
            provider=self.name,
            model=self.model,
            maximum_cost_inr=maximum_cost,
        )

        try:
            result = await self.client.responses.create(
                model=self.model,
                instructions=request.system_prompt or None,
                input=request.user_prompt,
                max_output_tokens=request.max_output_tokens,
                reasoning={"effort": "none"},
            )
            content = result.output_text
            if not content:
                raise ProviderConfigurationError("OpenAI returned an empty model response.")

            usage = result.usage
            input_tokens = usage.input_tokens if usage else estimated_input_tokens
            output_tokens = usage.output_tokens if usage else request.max_output_tokens
            actual_cost = self._cost_inr(input_tokens, output_tokens)
            self.ledger.settle(
                reservation_id,
                actual_cost_inr=actual_cost,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )
            return ModelResponse(
                content=content,
                provider=self.name,
                model=self.model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                estimated_cost_inr=actual_cost,
            )
        except Exception as exc:
            self.ledger.release(reservation_id)
            translated = _translate_provider_error(exc, self.name)
            if translated is exc:
                raise
            raise translated from exc


def build_providers(
    settings: Settings, budget_ledger: BudgetLedger
) -> dict[str, ModelProvider]:
    """Build only providers whose credentials/configuration are available."""
    providers: dict[str, ModelProvider] = {"ollama": OllamaProvider(settings)}
    if settings.groq_api_key:
        providers["groq"] = GroqProvider(settings)
    if settings.openai_api_key:
        providers["openai"] = OpenAIProvider(settings, budget_ledger)
    return providers
