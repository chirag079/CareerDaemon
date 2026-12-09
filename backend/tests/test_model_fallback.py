import pytest

from careerdemon.models.contracts import ModelRequest, ModelResponse, TaskType
from careerdemon.models.router import ModelRouter


class FakeProvider:
    def __init__(self, name: str, *, fails: bool = False) -> None:
        self.name = name
        self.fails = fails
        self.calls = 0

    async def generate(self, request: ModelRequest) -> ModelResponse:
        self.calls += 1
        if self.fails:
            raise RuntimeError("simulated provider outage")
        return ModelResponse(
            content="ok",
            provider=self.name,
            model="test-model",
        )


@pytest.mark.asyncio
async def test_critical_review_falls_back_when_openai_fails():
    openai = FakeProvider("openai", fails=True)
    groq = FakeProvider("groq")
    ollama = FakeProvider("ollama")
    router = ModelRouter()
    response = await router.generate(
        ModelRequest(task=TaskType.CRITICAL_REVIEW, user_prompt="Review this."),
        {"openai": openai, "groq": groq, "ollama": ollama},
        groq_configured=True,
        openai_configured=True,
    )
    assert response.provider == "groq"
    assert response.fallback_used is True
    assert openai.calls == 1
    assert groq.calls == 1
    assert ollama.calls == 0


@pytest.mark.asyncio
async def test_local_default_does_not_call_paid_providers():
    ollama = FakeProvider("ollama")
    groq = FakeProvider("groq")
    openai = FakeProvider("openai")
    response = await ModelRouter().generate(
        ModelRequest(task=TaskType.JOB_EXTRACTION, user_prompt="Extract fields."),
        {"ollama": ollama, "groq": groq, "openai": openai},
        groq_configured=True,
        openai_configured=True,
    )
    assert response.provider == "ollama"
    assert groq.calls == 0
    assert openai.calls == 0
