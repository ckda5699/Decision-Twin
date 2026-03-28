from __future__ import annotations

import json
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_DIR = ROOT / "decision_twin" / "examples" / "benchmark"
REQUESTS_DIR = BENCHMARK_DIR / "requests"

FIRST_NAME_PREFIXES = [
    "Ad", "Al", "Am", "An", "Ar", "As", "Be", "Ca", "Da",
    "De", "El", "Em", "Fa", "Gi", "Ha", "Io", "Ja", "Ka",
    "Le", "Ma", "Na", "No", "Ol", "Ra", "Sa", "Te", "Vi",
]
FIRST_NAME_SUFFIXES = [
    "ara", "den", "elis", "ian", "ira", "ena", "orin", "aya", "eth", "io",
    "ina", "or", "ette", "ius", "ana", "iel", "ona", "eris", "ila", "eon",
]
LAST_NAME_PREFIXES = [
    "Alv", "Berk", "Cor", "Dalm", "Eld", "Fen", "Gran", "Hal", "Iv",
    "Jor", "Kess", "Lor", "Marn", "Nor", "Orv", "Pell", "Quen", "Rav",
    "Sol", "Tor", "Ulm", "Voss", "Wend", "Xav", "Yor", "Zenn", "Bran",
]
LAST_NAME_SUFFIXES = [
    "anen", "berg", "croft", "dahl", "en", "ford", "gren", "hart", "ian", "jev",
    "kas", "lund", "mere", "nov", "or", "port", "quist", "rov", "sen", "vik",
]
INTERNAL_TITLES = [
    "Director of Plant Performance",
    "Head of Manufacturing Excellence",
    "Regional Operations Director",
    "Director of Quality Transformation",
    "Plant Turnaround Director",
    "Head of Supply Chain Integration",
]
EXTERNAL_TITLES = [
    "SVP Transformation",
    "VP Operations Strategy",
    "Managing Director Manufacturing",
    "Partner, Industrial Transformation",
    "Global Program Director",
    "VP Quality and Operations",
]
HEADLINES = [
    "Plant operations leader with transformation delivery experience",
    "Cross-regional manufacturing transformation leader",
    "Operations and quality turnaround executive",
    "Industrial program leader with restructuring exposure",
    "Leadership operator with execution and stakeholder depth",
    "Transformation office leader for manufacturing scale-ups",
]
DOMAINS = [
    "automotive manufacturing",
    "battery operations",
    "supply chain transformation",
    "quality recovery",
    "plant turnaround",
    "program governance",
    "industrial transformation",
    "digital operations",
]
REGIONS = [
    "Germany", "Poland", "Hungary", "UK", "Spain", "France", "Italy", "Sweden", "US",
    "Mexico", "China", "India", "Japan", "South Korea", "Czech Republic", "Austria",
]
PROJECTS = [
    "Led regional restructuring office",
    "Stabilized multi-plant recovery program",
    "Implemented manufacturing operating rhythm",
    "Ran supplier resilience war room",
    "Built transformation governance for turnaround",
    "Delivered quality containment and restart plan",
    "Scaled EV launch readiness office",
    "Led digital operations rollout across plants",
]
STRENGTHS = [
    "operational credibility",
    "transformation governance",
    "cross-functional leadership",
    "stakeholder management",
    "labor-sensitive change leadership",
    "regional coordination",
    "quality discipline",
    "execution speed",
]
CONCERNS = [
    "less visible digital transformation ownership",
    "limited direct battery-domain exposure",
    "needs deeper HQ stakeholder calibration",
    "less internal-context familiarity",
    "narrower quality-system exposure",
    "light APAC exposure",
]


def build_candidate(index: int, first_name: str, last_name: str) -> dict[str, object]:
    rng = random.Random(index + 19)
    source = "internal" if index % 10 < 6 else "external"
    title_pool = INTERNAL_TITLES if source == "internal" else EXTERNAL_TITLES
    title = title_pool[index % len(title_pool)]
    years_experience = 10 + (index % 15) + rng.randint(0, 7)
    leadership_experience = max(5, years_experience - rng.randint(5, 10))
    primary_region = REGIONS[index % len(REGIONS)]
    region_choices = rng.sample(REGIONS, k=3)
    if primary_region not in region_choices:
        region_choices[0] = primary_region
    domain_choices = rng.sample(DOMAINS, k=2 if index % 3 else 3)
    notable_projects = rng.sample(PROJECTS, k=2)
    strengths = rng.sample(STRENGTHS, k=3)
    concerns = [] if source == "internal" and index % 7 == 0 else rng.sample(CONCERNS, k=1)
    profile_summary = (
        f"{'Internal' if source == 'internal' else 'External'} leader with {years_experience} years "
        f"of experience across {', '.join(region_choices[:2])}, strong exposure to "
        f"{domain_choices[0]}, and a track record in {notable_projects[0].lower()}."
    )
    return {
        "id": f"cand-{index:04d}",
        "name": f"{first_name} {last_name}",
        "source": source,
        "headline": HEADLINES[index % len(HEADLINES)],
        "title": title,
        "years_experience": years_experience,
        "domain_experience": domain_choices,
        "leadership_experience": leadership_experience,
        "regions_exposed": region_choices,
        "notable_projects": notable_projects,
        "strengths": strengths,
        "concerns": concerns,
        "profile_summary": profile_summary,
    }


def unique_first_name(index: int) -> str:
    prefix = FIRST_NAME_PREFIXES[index // len(FIRST_NAME_SUFFIXES)]
    suffix = FIRST_NAME_SUFFIXES[index % len(FIRST_NAME_SUFFIXES)]
    return f"{prefix}{suffix}"


def unique_last_name(index: int) -> str:
    prefix = LAST_NAME_PREFIXES[index // len(LAST_NAME_SUFFIXES)]
    suffix = LAST_NAME_SUFFIXES[index % len(LAST_NAME_SUFFIXES)]
    return f"{prefix}{suffix}"


def build_catalog() -> list[dict[str, object]]:
    total_profiles = len(FIRST_NAME_PREFIXES) * len(FIRST_NAME_SUFFIXES)
    return [
        build_candidate(
            index + 1,
            unique_first_name(index),
            unique_last_name(index),
        )
        for index in range(total_profiles)
    ]


def build_scenarios() -> list[dict[str, object]]:
    return [
        {
            "key": "01_emea_restructuring",
            "role": {
                "role_id": "vp-manufacturing-transformation-emea",
                "title": "VP Manufacturing Transformation",
                "level": "VP",
                "department": "Manufacturing",
                "location": "Munich",
                "base_role_summary": "Lead a manufacturing transformation program across multiple European plants while protecting operational continuity and leadership credibility with regional stakeholders.",
                "must_have_competencies": ["manufacturing transformation", "plant operations", "stakeholder management"],
                "nice_to_have_competencies": ["regional complexity management", "digital transformation"],
                "base_competency_weights": {
                    "manufacturing transformation": 0.3,
                    "plant operations": 0.28,
                    "stakeholder management": 0.22,
                    "regional complexity management": 0.2,
                },
                "success_outcomes": [
                    "stabilize execution across delayed plants",
                    "accelerate transformation without damaging continuity",
                    "maintain labor-sensitive credibility",
                ],
            },
            "scenario": {
                "scenario_id": "emea-restructuring",
                "title": "EMEA Plant Restructuring Push",
                "business_scenario": "BMW needs to accelerate an EMEA restructuring program across delayed plants. Speed matters, but continuity, labor sensitivity, and regional coordination complexity remain high.",
                "business_unit": "Manufacturing",
                "region": "EMEA",
                "time_horizon": "6 months",
            },
            "constraints": {
                "shortlist_size": 4,
                "hiring_window_days": 45,
                "target_start_days": 60,
                "prioritize_internal_candidates": True,
                "mandatory_competencies": ["plant operations", "stakeholder management"],
                "require_regional_experience": ["Germany", "Poland"],
            },
            "team_context": {
                "team_summary": "Operations depth is solid, but transformation governance and cross-plant alignment are inconsistent.",
                "leadership_gaps": ["transformation governance", "regional alignment"],
                "current_priorities": ["execution speed", "operational stability", "labor-sensitive change management"],
                "regions_covered": ["Germany", "Hungary", "UK"],
                "constraints": ["politically sensitive restructuring", "limited onboarding time"],
            },
            "candidate_ids": {
                "internal": ["cand-0018", "cand-0041", "cand-0060", "cand-0114", "cand-0151", "cand-0180", "cand-0237", "cand-0301", "cand-0330"],
                "external": ["cand-0056", "cand-0098", "cand-0125", "cand-0197", "cand-0244", "cand-0296", "cand-0347", "cand-0401", "cand-0454"],
            },
        },
        {
            "key": "02_quality_recovery",
            "role": {
                "role_id": "svP-quality-recovery",
                "title": "SVP Quality Recovery",
                "level": "SVP",
                "department": "Quality",
                "location": "Munich",
                "base_role_summary": "Lead a regional quality recovery and operating-discipline program after a high-visibility issue while restoring confidence across plants and supplier interfaces.",
                "must_have_competencies": ["quality recovery", "stakeholder management", "operations"],
                "nice_to_have_competencies": ["supplier recovery", "crisis leadership"],
                "base_competency_weights": {
                    "quality recovery": 0.34,
                    "operations": 0.26,
                    "stakeholder management": 0.22,
                    "supplier recovery": 0.18,
                },
                "success_outcomes": ["contain quality escape risk", "restore process confidence", "stabilize supplier and plant governance"],
            },
            "scenario": {
                "scenario_id": "quality-recovery",
                "title": "Regional Quality Recovery",
                "business_scenario": "A quality incident has created pressure to restore operational discipline quickly while preserving trust with plants, suppliers, and leadership stakeholders.",
                "business_unit": "Quality",
                "region": "EMEA",
                "time_horizon": "4 months",
            },
            "constraints": {
                "shortlist_size": 3,
                "hiring_window_days": 35,
                "target_start_days": 45,
                "prioritize_internal_candidates": True,
                "mandatory_competencies": ["quality recovery", "stakeholder management"],
                "require_regional_experience": ["Germany"],
            },
            "team_context": {
                "team_summary": "Current quality leadership has depth in systems, but lacks visible crisis-recovery ownership.",
                "leadership_gaps": ["crisis leadership", "supplier escalation"],
                "current_priorities": ["quality containment", "communication discipline", "stability"],
                "regions_covered": ["Germany", "Spain"],
                "constraints": ["high visibility", "tight timeline"],
            },
            "candidate_ids": {
                "internal": ["cand-0007", "cand-0030", "cand-0073", "cand-0108", "cand-0139", "cand-0194", "cand-0217", "cand-0279", "cand-0324"],
                "external": ["cand-0046", "cand-0084", "cand-0147", "cand-0186", "cand-0252", "cand-0316", "cand-0368", "cand-0412", "cand-0483"],
            },
        },
        {
            "key": "03_ev_launch_ramp",
            "role": {
                "role_id": "vp-ev-launch-operations",
                "title": "VP EV Launch Operations",
                "level": "VP",
                "department": "Manufacturing",
                "location": "Debrecen",
                "base_role_summary": "Lead EV launch readiness across new production lines while balancing delivery speed, quality control, and cross-functional launch governance.",
                "must_have_competencies": ["launch management", "program governance", "operations"],
                "nice_to_have_competencies": ["battery operations", "quality discipline"],
                "base_competency_weights": {
                    "launch management": 0.3,
                    "program governance": 0.25,
                    "operations": 0.25,
                    "battery operations": 0.2,
                },
                "success_outcomes": ["hit launch milestones", "avoid ramp instability", "coordinate multi-function readiness"],
            },
            "scenario": {
                "scenario_id": "ev-launch-ramp",
                "title": "EV Launch Ramp",
                "business_scenario": "BMW is preparing a time-sensitive EV launch. Delivery speed is high priority, but quality instability and cross-functional readiness risk are significant.",
                "business_unit": "Manufacturing",
                "region": "EMEA",
                "time_horizon": "5 months",
            },
            "constraints": {
                "shortlist_size": 4,
                "hiring_window_days": 30,
                "target_start_days": 45,
                "prioritize_internal_candidates": False,
                "mandatory_competencies": ["launch management", "program governance"],
                "require_regional_experience": ["Hungary", "Germany"],
            },
            "team_context": {
                "team_summary": "Launch team is ambitious but fragmented between program office and plant execution.",
                "leadership_gaps": ["battery launch governance", "cross-functional cadence"],
                "current_priorities": ["speed", "quality at ramp", "cross-team synchronization"],
                "regions_covered": ["Germany", "Hungary"],
                "constraints": ["compressed launch clock", "high executive visibility"],
            },
            "candidate_ids": {
                "internal": ["cand-0012", "cand-0049", "cand-0091", "cand-0150", "cand-0213", "cand-0264", "cand-0300", "cand-0378", "cand-0431"],
                "external": ["cand-0066", "cand-0117", "cand-0175", "cand-0228", "cand-0288", "cand-0355", "cand-0394", "cand-0462", "cand-0507"],
            },
        },
        {
            "key": "04_supplier_disruption",
            "role": {
                "role_id": "vp-supply-resilience",
                "title": "VP Supply Resilience",
                "level": "VP",
                "department": "Supply Chain",
                "location": "Spartanburg",
                "base_role_summary": "Lead a supplier resilience response and operating-model reset while protecting output continuity and restoring cross-border coordination.",
                "must_have_competencies": ["supply chain transformation", "operations", "stakeholder management"],
                "nice_to_have_competencies": ["risk response", "cross-border coordination"],
                "base_competency_weights": {
                    "supply chain transformation": 0.32,
                    "operations": 0.24,
                    "stakeholder management": 0.24,
                    "risk response": 0.2,
                },
                "success_outcomes": ["restore supply continuity", "reduce disruption risk", "stabilize cross-functional decision cadence"],
            },
            "scenario": {
                "scenario_id": "supplier-disruption",
                "title": "Supplier Disruption Response",
                "business_scenario": "A supplier disruption is creating delivery risk across North America. The business needs fast operational recovery, but also stronger program discipline and supplier-governance control.",
                "business_unit": "Supply Chain",
                "region": "North America",
                "time_horizon": "3 months",
            },
            "constraints": {
                "shortlist_size": 3,
                "hiring_window_days": 40,
                "target_start_days": 50,
                "prioritize_internal_candidates": False,
                "mandatory_competencies": ["operations", "stakeholder management"],
                "require_regional_experience": ["US", "Mexico"],
            },
            "team_context": {
                "team_summary": "Regional leaders have supplier depth but uneven transformation-program discipline.",
                "leadership_gaps": ["risk response", "cross-border control tower leadership"],
                "current_priorities": ["output continuity", "supplier recovery", "faster escalations"],
                "regions_covered": ["US"],
                "constraints": ["cross-border complexity", "high cost of delay"],
            },
            "candidate_ids": {
                "internal": ["cand-0023", "cand-0088", "cand-0141", "cand-0209", "cand-0249", "cand-0312", "cand-0361", "cand-0426", "cand-0499"],
                "external": ["cand-0052", "cand-0105", "cand-0162", "cand-0231", "cand-0293", "cand-0338", "cand-0406", "cand-0471", "cand-0534"],
            },
        },
        {
            "key": "05_sdv_acceleration",
            "role": {
                "role_id": "vp-software-defined-vehicle-ops",
                "title": "VP Software-Defined Vehicle Operations",
                "level": "VP",
                "department": "Product and Operations",
                "location": "Munich",
                "base_role_summary": "Lead the operating model for a software-defined vehicle push where cross-functional execution, transformation pace, and organizational translation are critical.",
                "must_have_competencies": ["digital transformation", "program governance", "cross-functional leadership"],
                "nice_to_have_competencies": ["automotive manufacturing", "change leadership"],
                "base_competency_weights": {
                    "digital transformation": 0.32,
                    "program governance": 0.26,
                    "cross-functional leadership": 0.24,
                    "change leadership": 0.18,
                },
                "success_outcomes": ["accelerate software-defined vehicle operating rhythm", "align product and operations leaders", "reduce delivery friction"],
            },
            "scenario": {
                "scenario_id": "sdv-acceleration",
                "title": "Software-Defined Vehicle Acceleration",
                "business_scenario": "Leadership wants to accelerate a software-defined vehicle program. The challenge is less pure continuity and more transformation depth, operating-model change, and organizational alignment under time pressure.",
                "business_unit": "Product and Operations",
                "region": "Global",
                "time_horizon": "9 months",
            },
            "constraints": {
                "shortlist_size": 4,
                "hiring_window_days": 55,
                "target_start_days": 75,
                "prioritize_internal_candidates": False,
                "mandatory_competencies": ["digital transformation", "cross-functional leadership"],
                "require_regional_experience": ["Germany"],
            },
            "team_context": {
                "team_summary": "Current leaders understand the product deeply but lack enough transformation operators who can translate strategy into execution cadence.",
                "leadership_gaps": ["operating-model translation", "cross-functional execution"],
                "current_priorities": ["transformation speed", "alignment", "delivery discipline"],
                "regions_covered": ["Germany", "US", "China"],
                "constraints": ["complex stakeholder map", "high change load"],
            },
            "candidate_ids": {
                "internal": ["cand-0019", "cand-0069", "cand-0129", "cand-0192", "cand-0240", "cand-0281", "cand-0342", "cand-0387", "cand-0458"],
                "external": ["cand-0039", "cand-0099", "cand-0158", "cand-0219", "cand-0275", "cand-0328", "cand-0419", "cand-0486", "cand-0527"],
            },
        },
        {
            "key": "06_battery_jv_integration",
            "role": {
                "role_id": "svp-battery-jv-integration",
                "title": "SVP Battery JV Integration",
                "level": "SVP",
                "department": "Strategy and Operations",
                "location": "Vienna",
                "base_role_summary": "Lead the integration of a battery joint venture into BMW's operating model while balancing governance, delivery speed, and regional stakeholder alignment.",
                "must_have_competencies": ["integration leadership", "program governance", "stakeholder management"],
                "nice_to_have_competencies": ["battery operations", "regional complexity management"],
                "base_competency_weights": {
                    "integration leadership": 0.32,
                    "program governance": 0.24,
                    "stakeholder management": 0.24,
                    "regional complexity management": 0.2,
                },
                "success_outcomes": ["integrate governance cleanly", "protect delivery speed", "reduce regional friction"],
            },
            "scenario": {
                "scenario_id": "battery-jv-integration",
                "title": "Battery JV Integration",
                "business_scenario": "BMW needs a leadership move that can integrate a battery JV quickly while avoiding governance drift and regional friction. Speed matters, but poor integration could create long-tail risk.",
                "business_unit": "Strategy and Operations",
                "region": "Europe",
                "time_horizon": "8 months",
            },
            "constraints": {
                "shortlist_size": 4,
                "hiring_window_days": 60,
                "target_start_days": 90,
                "prioritize_internal_candidates": True,
                "mandatory_competencies": ["program governance", "stakeholder management"],
                "require_regional_experience": ["Austria", "Germany"],
            },
            "team_context": {
                "team_summary": "Executive sponsors are aligned on ambition but still unclear on the integration operating model.",
                "leadership_gaps": ["integration governance", "regional translation"],
                "current_priorities": ["delivery speed", "governance clarity", "partner alignment"],
                "regions_covered": ["Germany", "Austria", "Hungary"],
                "constraints": ["multi-party governance", "strategic visibility"],
            },
            "candidate_ids": {
                "internal": ["cand-0026", "cand-0077", "cand-0134", "cand-0189", "cand-0267", "cand-0319", "cand-0372", "cand-0447", "cand-0518"],
                "external": ["cand-0044", "cand-0102", "cand-0166", "cand-0222", "cand-0291", "cand-0359", "cand-0421", "cand-0476", "cand-0538"],
            },
        },
    ]


def build_request(scenario_spec: dict[str, object], catalog_map: dict[str, dict[str, object]]) -> dict[str, object]:
    candidate_ids = scenario_spec["candidate_ids"]
    assert isinstance(candidate_ids, dict)
    selected_ids = list(candidate_ids["internal"])[:8] + list(candidate_ids["external"])[:8]
    return {
        "role": scenario_spec["role"],
        "scenario": scenario_spec["scenario"],
        "constraints": scenario_spec["constraints"],
        "team_context": scenario_spec["team_context"],
        "candidates": [catalog_map[candidate_id] for candidate_id in selected_ids],
    }


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def main() -> None:
    random.seed(42)
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)
    REQUESTS_DIR.mkdir(parents=True, exist_ok=True)

    catalog = build_catalog()
    catalog_map = {item["id"]: item for item in catalog}
    scenarios = build_scenarios()
    requests_manifest: list[dict[str, object]] = []

    write_json(BENCHMARK_DIR / "candidate_catalog_540.json", catalog)
    write_json(BENCHMARK_DIR / "scenario_suite.json", scenarios)

    for scenario in scenarios:
        request_payload = build_request(scenario, catalog_map)
        request_path = REQUESTS_DIR / f"{scenario['key']}.json"
        write_json(request_path, request_payload)
        requests_manifest.append(
            {
                "scenario_key": scenario["key"],
                "request_file": str(request_path.relative_to(ROOT)).replace("\\", "/"),
                "candidate_count": len(request_payload["candidates"]),
            }
        )

    write_json(
        BENCHMARK_DIR / "benchmark_manifest.json",
        {
            "catalog_file": "decision_twin/examples/benchmark/candidate_catalog_540.json",
            "scenario_suite_file": "decision_twin/examples/benchmark/scenario_suite.json",
            "request_files": requests_manifest,
            "notes": [
                "The full catalog is for sourcing-strategy and data-volume testing.",
                "The request files keep the candidate set under the live ADK workflow limit.",
            ],
        },
    )


if __name__ == "__main__":
    main()
