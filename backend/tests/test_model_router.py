from careerdemon.models.contracts import TaskType
from careerdemon.models.router import ModelRouter


def test_routine_jobs_use_local_model_with_groq_fallback():
    decision = ModelRouter().route(
        TaskType.JOB_EXTRACTION, groq_configured=True, openai_configured=True
    )
    assert decision.primary == "ollama"
    assert decision.fallback == "groq"


def test_critical_review_uses_openai_when_configured():
    decision = ModelRouter().route(
        TaskType.CRITICAL_REVIEW, groq_configured=True, openai_configured=True
    )
    assert decision.primary == "openai"
    assert decision.fallback == "groq"


def test_critical_review_uses_groq_when_openai_is_not_configured():
    decision = ModelRouter().route(
        TaskType.CRITICAL_REVIEW, groq_configured=True, openai_configured=False
    )
    assert decision.primary == "groq"
    assert decision.fallback == "ollama"


def test_critical_review_falls_back_to_local_without_hosted_providers():
    decision = ModelRouter().route(
        TaskType.CRITICAL_REVIEW, groq_configured=False, openai_configured=False
    )
    assert decision.primary == "ollama"
    assert decision.fallback is None
