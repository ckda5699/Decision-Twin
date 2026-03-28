from __future__ import annotations

from supabase import Client, create_client

from decision_twin.app.core.config import Settings
from decision_twin.app.core.errors import ConfigurationError


def create_supabase_client(settings: Settings) -> Client:
    """Creates a Supabase client from application settings."""

    if not settings.persistence_enabled:
        raise ConfigurationError(
            "Supabase persistence is not configured. Set SUPABASE_URL and "
            "SUPABASE_SERVICE_ROLE_KEY."
        )
    return create_client(
        str(settings.supabase_url),
        settings.supabase_service_role_key,
    )
