from __future__ import annotations

from google.cloud.firestore import Client

from decision_twin.app.core.config import Settings


def create_firestore_client(settings: Settings) -> Client:
    """Creates a Firestore client using ADC or the Cloud Run service account."""

    client_kwargs: dict[str, str] = {"database": settings.firestore_database_id}
    if settings.google_cloud_project:
        client_kwargs["project"] = settings.google_cloud_project
    return Client(**client_kwargs)
