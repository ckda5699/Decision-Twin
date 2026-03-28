from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from decision_twin.app.core.config import Settings, get_settings
from decision_twin.app.db.firestore import create_firestore_client
from decision_twin.app.schemas.decision import CandidateProfileInput
from decision_twin.app.services.candidate_catalog import FirestoreCandidateCatalogRepository


DEFAULT_FIXTURE_PATH = (
    Path(__file__).resolve().parents[1] / "examples" / "benchmark" / "candidate_catalog_540.json"
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Seeds the benchmark candidate catalog into Firestore."
    )
    parser.add_argument(
        "--fixture",
        default=str(DEFAULT_FIXTURE_PATH),
        help="Path to the candidate catalog JSON file.",
    )
    parser.add_argument(
        "--project",
        default=None,
        help="Override the Google Cloud project. Defaults to GOOGLE_CLOUD_PROJECT or ADC project.",
    )
    parser.add_argument(
        "--database",
        default=None,
        help="Override the Firestore database id. Defaults to FIRESTORE_DATABASE_ID.",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Override the Firestore collection prefix. Defaults to FIRESTORE_COLLECTION_PREFIX.",
    )
    return parser


def _load_candidates(path: Path) -> list[CandidateProfileInput]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("Candidate catalog fixture must contain a JSON array.")
    return [CandidateProfileInput.model_validate(item) for item in payload]


async def _seed_candidates(args: argparse.Namespace) -> int:
    settings = get_settings()
    effective_settings = Settings.model_validate(
        {
            **settings.model_dump(mode="python"),
            "google_cloud_project": args.project or settings.google_cloud_project,
            "firestore_database_id": args.database or settings.firestore_database_id,
            "firestore_collection_prefix": args.prefix or settings.firestore_collection_prefix,
            "persistence_backend": "firestore",
        }
    )
    fixture_path = Path(args.fixture).resolve()
    candidates = _load_candidates(fixture_path)
    client = create_firestore_client(effective_settings)
    repository = FirestoreCandidateCatalogRepository(
        client=client,
        collection_prefix=effective_settings.firestore_collection_prefix,
    )
    written = await repository.upsert_candidates(candidates)
    collection_name = f"{effective_settings.firestore_collection_prefix}_candidate_catalog"
    print(
        f"Seeded {written} candidates into Firestore collection '{collection_name}' "
        f"(project={effective_settings.google_cloud_project or 'adc-default'}, "
        f"database={effective_settings.firestore_database_id})."
    )
    return written


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    asyncio.run(_seed_candidates(args))


if __name__ == "__main__":
    main()
