"""Task-based model routing policy.

Provider adapters and budget accounting are deliberately separate. This module only
selects a provider; later phases will add retries, token accounting, and circuit breakers.
"""

from dataclasses import dataclass

from careerdemon.models.contracts import TaskType


@dataclass(frozen=True)
class RoutingDecision:
    primary: str
    fallback: str | None
    reason: str


class ModelRouter:
    """Select the inference tier appropriate to the task."""

    LOCAL_TASKS = {
        TaskType.JOB_EXTRACTION,
        TaskType.JOB_CLASSIFICATION,
        TaskType.RESUME_MATCHING,
        TaskType.RECRUITER_MESSAGE,
    }
    GROQ_TASKS = {
        TaskType.COMPLEX_REASONING,
        TaskType.APPLICATION_ANSWER,
    }
    OPENAI_TASKS = {
        TaskType.CRITICAL_REVIEW,
    }

    def route(
        self,
        task: TaskType,
        *,
        groq_configured: bool,
        openai_configured: bool,
    ) -> RoutingDecision:
        if task in self.OPENAI_TASKS and openai_configured:
            return RoutingDecision("openai", "groq" if groq_configured else "ollama",
                                   "Critical review is explicitly routed to OpenAI.")
        if task in self.GROQ_TASKS and groq_configured:
            return RoutingDecision("groq", "ollama", "Complex task routed to hosted reasoning.")
        if task == TaskType.RESUME_REWRITE and groq_configured:
            return RoutingDecision("groq", "ollama", "Resume rewriting uses stronger reasoning.")
        return RoutingDecision("ollama", None, "Local-first default; no hosted call required.")
