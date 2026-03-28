from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SUPPORTED_PERSISTENCE_BACKENDS = {"memory", "firestore"}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Decision Twin Backend"
    app_version: str = "0.1.0"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    workflow_version: str = "decision_twin_mvp_v1"
    log_level: str = "INFO"
    cors_allow_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["*"]
    )

    port: int = 8080

    adk_app_name: str = "decision-twin"
    openrouter_api_key: str | None = None
    openrouter_api_base: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openrouter/nvidia/nemotron-3-nano-30b-a3b:free"
    openrouter_site_url: AnyHttpUrl | None = None
    openrouter_app_name: str | None = None
    model_temperature: float = 0.2

    persistence_backend: str = "memory"
    google_cloud_project: str | None = None
    firestore_database_id: str = "(default)"
    firestore_collection_prefix: str = "decision_twin"

    default_shortlist_size: int = Field(default=5, ge=1, le=10)

    @field_validator("cors_allow_origins", mode="before")
    @classmethod
    def _parse_cors_allow_origins(cls, value: Any) -> list[str]:
        if value is None:
            return ["*"]
        if isinstance(value, list):
            return value
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped or stripped == "*":
                return ["*"]
            return [item.strip() for item in stripped.split(",") if item.strip()]
        raise TypeError("Invalid CORS origins value.")

    @field_validator("openrouter_site_url", mode="before")
    @classmethod
    def _empty_url_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator(
        "openrouter_api_key",
        "openrouter_app_name",
        "google_cloud_project",
        mode="before",
    )
    @classmethod
    def _empty_string_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("persistence_backend", mode="before")
    @classmethod
    def _normalize_persistence_backend(cls, value: Any) -> str:
        if value is None:
            return "memory"
        if not isinstance(value, str):
            raise TypeError("Persistence backend must be a string.")
        backend = value.strip().lower() or "memory"
        if backend not in SUPPORTED_PERSISTENCE_BACKENDS:
            raise ValueError(
                f"Unsupported persistence backend '{backend}'. "
                f"Expected one of: {', '.join(sorted(SUPPORTED_PERSISTENCE_BACKENDS))}."
            )
        return backend

    @field_validator("firestore_collection_prefix", mode="before")
    @classmethod
    def _normalize_collection_prefix(cls, value: Any) -> str:
        if value is None:
            return "decision_twin"
        if not isinstance(value, str):
            raise TypeError("Firestore collection prefix must be a string.")
        normalized = value.strip()
        return normalized or "decision_twin"

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openrouter_api_key)

    @property
    def persistence_enabled(self) -> bool:
        return self.persistence_backend != "memory"


@lru_cache
def get_settings() -> Settings:
    """Returns the cached application settings."""

    return Settings()
