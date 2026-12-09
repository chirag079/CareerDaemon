import pytest

from careerdemon.config import Settings
from careerdemon.models.contracts import ModelRequest, ModelResponse, TaskType
from careerdemon.models.errors import TransientProviderError
from careerdemon.models.service import ModelService


class FakeProvider:
    def __init__(self, name, *, fail_count=0):
        self.name = name
        self.fail_count = fail_count
        self.calls = 0

    async def generate(self, request):
        self.calls += 1
        if self.calls <= self.fail_count:
            raise TransientProviderError("temporary test failure")
        return ModelResponse(
            content=f"response from {self.name}",
            provider=self.name,
            model="test-model",
        )


@pytest.mark.asyncio
async def test_local_task_uses_ollama_without_hosted_calls():
    settings = Settings(_env_file=None, model_max_retries=0)
    ollama = FakeProvider("ollama")
    groq = FakeProvider("groq")
    service = ModelService(settings, {"ollama": ollama, "groq": groq})

    result = await service.generate(
        ModelRequest(task=TaskType.JOB_EXTRACTION, user_prompt="Extract this job.")
    )

    assert result.provider == "ollama"
    assert groq.calls == 0


@pytest.mark.asyncio
async def test_transient_groq_failure_falls_back_to_local():
    settings = Settings(
        _env_file=None,
        model_max_retries=0,
        model_retry_base_seconds=0.001,
    )
    groq = FakeProvider("groq", fail_count=1)
    ollama = FakeProvider("ollama")
    service = ModelService(settings, {"groq": groq, "ollama": ollama})

    result = await service.generate(
        ModelRequest(task=TaskType.COMPLEX_REASONING, user_prompt="Reason about this.")
    )

    assert result.provider == "ollama"
    assert result.fallback_used is True


@pytest.mark.asyncio
async def test_transient_failure_retries_before_returning():
    settings = Settings(
        _env_file=None,
        model_max_retries=1,
        model_retry_base_seconds=0.001,
    )
    ollama = FakeProvider("ollama", fail_count=1)
    service = ModelService(settings, {"ollama": ollama})

    result = await service.generate(
        ModelRequest(task=TaskType.JOB_EXTRACTION, user_prompt="Extract this job.")
    )

    assert result.provider == "ollama"
    assert ollama.calls == 2
