from __future__ import annotations

from fastapi.testclient import TestClient

from decision_twin.app.core.dependencies import get_open_role_service
from decision_twin.app.main import app
from decision_twin.app.services.open_roles import (
    InMemoryOpenRoleRepository,
    OpenRoleService,
)


def _sample_open_role_payload() -> dict:
    return {
        "requisition_id": "req-vp-digital-ops-dach-001",
        "created_at": "2026-03-29T10:00:00Z",
        "created_by": "hr-team",
        "status": "pending_analysis",
        "role": {
            "role_id": "head-digital-operations-dach",
            "title": "Head of Digital Operations",
            "level": "Director",
            "department": "Technology",
            "location": "Berlin",
            "region": "DACH",
            "time_horizon": "6 months",
            "base_role_summary": "Lead digital transformation and operations across DACH, driving technology adoption and operational excellence.",
            "must_have_competencies": [
                "digital transformation",
                "operations management",
            ],
            "nice_to_have_competencies": ["agile methodology"],
            "base_competency_weights": {
                "digital transformation": 0.55,
                "operations management": 0.45,
            },
            "success_outcomes": [
                "Digitize core operations across DACH within 6 months",
                "Deliver measurable efficiency gains across business units",
            ],
        },
        "scenario": {
            "scenario_id": "dach-digital-ops-q2-2026",
            "title": "DACH Digital Operations Transformation",
            "business_scenario": "BMW DACH region needs to accelerate digital operations transformation after a strategic review, with fragmented coordination and pressure to deliver measurable efficiency gains within two quarters.",
            "business_unit": "Technology",
            "region": "DACH",
            "time_horizon": "6 months",
        },
        "constraints": {
            "shortlist_size": 3,
            "hiring_window_days": 45,
            "target_start_days": 60,
            "prioritize_internal_candidates": False,
            "mandatory_competencies": [
                "digital transformation",
                "operations management",
            ],
            "require_regional_experience": [
                "Germany",
                "Austria",
                "Switzerland",
            ],
        },
        "team_context": {
            "team_summary": "Current DACH technology team is strong in infrastructure but lacks digital transformation leadership.",
            "leadership_gaps": [
                "digital transformation governance",
                "cross-unit digital coordination",
            ],
            "current_priorities": [
                "legacy system modernization",
                "operational efficiency",
            ],
            "regions_covered": ["Germany", "Austria", "Switzerland"],
            "constraints": [
                "limited internal digital transformation bench",
                "aggressive timeline pressure",
            ],
        },
        "candidates": [
            {
                "id": "cand-dach-001",
                "name": "Lucas Hartmann",
                "source": "internal",
                "headline": "Senior digital operations leader with BMW DACH experience",
                "title": "Senior Manager Digital Operations",
                "years_experience": 14,
                "domain_experience": [
                    "digital transformation",
                    "automotive operations",
                ],
                "leadership_experience": 7,
                "regions_exposed": ["Germany", "Austria", "Czech Republic"],
                "notable_projects": [
                    "Led BMW DACH process digitization program",
                ],
                "strengths": [
                    "strong internal network",
                    "BMW process knowledge",
                ],
                "concerns": [
                    "limited large-scale transformation experience",
                ],
                "profile_summary": "Internal digital operations leader with deep BMW DACH knowledge and strong stakeholder relationships.",
            }
        ],
    }


def test_open_roles_crud_endpoints() -> None:
    service = OpenRoleService(InMemoryOpenRoleRepository())
    app.dependency_overrides[get_open_role_service] = lambda: service
    client = TestClient(app)

    payload = _sample_open_role_payload()

    create_response = client.post("/api/v1/open-roles", json=payload)
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["requisition_id"] == payload["requisition_id"]
    assert created["role"]["title"] == "Head of Digital Operations"

    list_response = client.get("/api/v1/open-roles?limit=10")
    assert list_response.status_code == 200
    listing = list_response.json()
    assert listing["total_roles"] == 1
    assert listing["roles"][0]["candidate_count"] == 1

    get_response = client.get(f"/api/v1/open-roles/{payload['requisition_id']}")
    assert get_response.status_code == 200
    assert get_response.json()["scenario"]["title"] == "DACH Digital Operations Transformation"

    updated_payload = _sample_open_role_payload()
    updated_payload["status"] = "active"
    updated_payload["role"]["location"] = "Munich"
    update_response = client.put(
        f"/api/v1/open-roles/{payload['requisition_id']}",
        json=updated_payload,
    )
    assert update_response.status_code == 200
    updated = update_response.json()
    assert updated["status"] == "active"
    assert updated["role"]["location"] == "Munich"

    delete_response = client.delete(f"/api/v1/open-roles/{payload['requisition_id']}")
    assert delete_response.status_code == 200
    assert delete_response.json() == {
        "deleted": True,
        "requisition_id": payload["requisition_id"],
    }

    missing_response = client.get(f"/api/v1/open-roles/{payload['requisition_id']}")
    assert missing_response.status_code == 404

    app.dependency_overrides.clear()


def test_open_role_update_rejects_mismatched_requisition_id() -> None:
    service = OpenRoleService(InMemoryOpenRoleRepository())
    app.dependency_overrides[get_open_role_service] = lambda: service
    client = TestClient(app)

    payload = _sample_open_role_payload()
    response = client.put("/api/v1/open-roles/req-mismatch", json=payload)

    assert response.status_code == 400
    assert "requisition_id" in response.json()["detail"]

    app.dependency_overrides.clear()
