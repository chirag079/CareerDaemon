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
        if task in self.OPENAI_TASKS:
            if openai_configured:
                fallback = "groq" if groq_configured else "ollama"
                return RoutingDecision(
                    "openai", fallback,
                    "Critical review uses the budget-controlled OpenAI tier."
                )
            if groq_configured:
                return RoutingDecision(
                    "groq", "ollama",
                    "OpenAI is not configured; use Groq for critical review."
                )

        if task in self.GROQ_TASKS and groq_configured:
            return RoutingDecision(
                "groq", "ollama", "Complex reasoning uses Groq, with local fallback."
            )

        if task == TaskType.RESUME_REWRITE and groq_configured:
            return RoutingDecision(
                "groq", "ollama", "Resume rewriting uses stronger reasoning when configured."
            )

        fallback = "groq" if groq_configured else None
        return RoutingDecision(
            "ollama",
            fallback,
            "Local-first default; Groq is used only if local inference is unavailable.",
        )
