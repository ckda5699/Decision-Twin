from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib import request


ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_MANIFEST = ROOT / "decision_twin" / "examples" / "benchmark" / "benchmark_manifest.json"


def post_json(url: str, payload: dict[str, object]) -> dict[str, object]:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with request.urlopen(req) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def get_json(url: str) -> dict[str, object]:
    with request.urlopen(url) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8080",
        help="Base URL for the running Decision Twin API.",
    )
    parser.add_argument(
        "--include-briefing",
        action="store_true",
        help="Fetch briefing and trace endpoints after each run.",
    )
    args = parser.parse_args()

    manifest = json.loads(BENCHMARK_MANIFEST.read_text(encoding="utf-8"))
    summaries: list[dict[str, object]] = []

    for item in manifest["request_files"]:
        request_path = ROOT / item["request_file"]
        payload = json.loads(request_path.read_text(encoding="utf-8"))
        result = post_json(f"{args.base_url}/api/v1/decision/run", payload)
        run_id = result["run_id"]
        summary: dict[str, object] = {
            "scenario_key": item["scenario_key"],
            "run_id": run_id,
            "recommended_candidate_id": result["ranking"][0]["candidate_id"],
            "recommended_candidate_name": result["ranking"][0]["candidate_name"],
            "recommended_strategy": result["sourcing_strategy"]["recommended_strategy"],
            "final_recommendation": result["final_recommendation"],
        }
        if args.include_briefing:
            summary["briefing"] = get_json(
                f"{args.base_url}/api/v1/decision/run/{run_id}/briefing"
            )["executive_brief"]
            summary["trace"] = get_json(
                f"{args.base_url}/api/v1/decision/run/{run_id}/trace"
            )
        summaries.append(summary)

    print(json.dumps({"runs": summaries}, indent=2))


if __name__ == "__main__":
    main()
