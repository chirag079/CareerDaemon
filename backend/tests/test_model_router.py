from careerdemon.models.contracts import TaskType
from careerdemon.models.router import ModelRouter


def test_routine_jobs_use_local_model():
    decision = ModelRouter().route(
        TaskType.JOB_EXTRACTION, groq_configured=True, openai_configured=True
    )
    assert decision.primary == "ollama"


def test_critical_review_uses_openai_when_configured():
    decision = ModelRouter().route(
        TaskType.CRITICAL_REVIEW, groq_configured=True, openai_configured=True
    )
    assert decision.primary == "openai"
    assert decision.fallback == "groq"


def test_critical_review_falls_back_to_local_without_openai():
    decision = ModelRouter().route(
        TaskType.CRITICAL_REVIEW, groq_configured=False, openai_configured=False
    )
    assert decision.primary == "ollama"
