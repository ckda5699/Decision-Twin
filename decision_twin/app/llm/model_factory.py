from __future__ import annotations

from google.adk.models.lite_llm import LiteLlm

from decision_twin.app.core.config import Settings
from decision_twin.app.core.errors import ConfigurationError


def build_openrouter_model(settings: Settings) -> LiteLlm:
    """Builds the ADK LiteLLM model wrapper for OpenRouter."""

    if not settings.llm_enabled:
        raise ConfigurationError(
            "OpenRouter access is not configured. Set OPENROUTER_API_KEY before "
            "calling decision endpoints."
        )

    headers: dict[str, str] = {}
    if settings.openrouter_site_url:
        headers["HTTP-Referer"] = str(settings.openrouter_site_url)
    if settings.openrouter_app_name:
        headers["X-Title"] = settings.openrouter_app_name

    kwargs: dict[str, object] = {
        "api_key": settings.openrouter_api_key,
        "api_base": settings.openrouter_api_base,
        "drop_params": True,
    }
    if headers:
        kwargs["headers"] = headers

    return LiteLlm(model=settings.openrouter_model, **kwargs)
