from __future__ import annotations

from uuid import uuid4

from decision_twin.app.services.candidate_catalog import CandidateCatalogService
from decision_twin.app.services.decision_service import DecisionService
from decision_twin.app.schemas.decision import (
    DecisionCompareRequest,
    DecisionCompareResponse,
    DecisionRunRequest,
    ScenarioComparisonItem,
)


class ComparisonService:
    """Scaffolded multi-scenario comparison service."""

    def __init__(
        self,
        decision_service: DecisionService,
        candidate_catalog_service: CandidateCatalogService,
    ) -> None:
        self._decision_service = decision_service
        self._candidate_catalog_service = candidate_catalog_service

    async def compare(self, request: DecisionCompareRequest) -> DecisionCompareResponse:
        hydrated_request = await self._candidate_catalog_service.hydrate_compare_request(request)
        comparisons: list[ScenarioComparisonItem] = []

        for scenario in hydrated_request.scenarios:
            run_id = str(uuid4())
            result = await self._decision_service.run_decision(
                run_id=run_id,
                request=DecisionRunRequest(
                    role=hydrated_request.role,
                    scenario=scenario,
                    candidates=hydrated_request.candidates,
                    candidate_ids=[],
                    constraints=hydrated_request.constraints,
                    team_context=hydrated_request.team_context,
                ),
            )
            top_rank = result.ranking[0]
            comparisons.append(
                ScenarioComparisonItem(
                    scenario_title=scenario.title,
                    run_id=result.run_id,
                    recommended_candidate_id=top_rank.candidate_id,
                    recommended_candidate_name=top_rank.candidate_name,
                    top_score=top_rank.fit_score,
                    explanation_summary=result.explanation_summary,
                )
            )

        summary = (
            "Comparison generated across scenario variants. "
            "Each item represents an independently persisted workflow run."
        )
        return DecisionCompareResponse(comparisons=comparisons, summary=summary)
