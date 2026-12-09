"""Task-based model routing policy."""

from dataclasses import dataclass

from careerdemon.models.contracts import TaskType


@dataclass(frozen=True)
class RoutingDecision:
    primary: str
    fallback: str | None
    reason: str


class ModelRouter:
    """Select an inference tier based on task complexity and configured providers."""

    OPENAI_TASKS = {TaskType.CRITICAL_REVIEW}
    GROQ_TASKS = {TaskType.COMPLEX_REASONING, TaskType.APPLICATION_ANSWER}

    def route(
        self,
        task: TaskType,
        *,
        groq_configured: bool,
        openai_configured: bool,
    ) -> RoutingDecision:
        if task in self.OPENAI_TASKS and openai_configured:
            fallback = "groq" if groq_configured else "ollama"
            return RoutingDecision(
                "openai", fallback, "Critical review uses the budget-controlled OpenAI tier."
            )

        if task in self.GROQ_TASKS and groq_configured:
            return RoutingDecision(
                "groq", "ollama", "Complex reasoning uses Groq, with local fallback."
            )

        if task == TaskType.RESUME_REWRITE and groq_configured:
            return RoutingDecision(
                "groq", "ollama", "Resume rewriting uses stronger reasoning when configured."
            )

        return RoutingDecision(
            "ollama", None, "Local-first default; hosted inference is not needed."
        )
