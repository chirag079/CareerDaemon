"""Errors used by the model provider and routing layers."""


class ModelProviderError(RuntimeError):
    """Base class for model-provider failures."""


class TransientProviderError(ModelProviderError):
    """A temporary provider failure that may succeed after retry or fallback."""


class ProviderConfigurationError(ModelProviderError):
    """A non-retryable provider configuration, authentication, or request error."""


class BudgetExceededError(ModelProviderError):
    """Raised when a request would exceed the configured OpenAI monthly budget."""
