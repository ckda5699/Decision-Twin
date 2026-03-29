# Decision Twin Backend

Decision Twin is a multi-agent, explainable decision intelligence backend for leadership hiring and placement. It ingests a business scenario, adapts role priorities dynamically, evaluates candidates against the changed context, recommends an internal-vs-external sourcing strategy, and returns a ranked recommendation with structured reasoning and traceable trade-offs.

## What This Repo Is

This repository is the backend runtime for a scenario-aware decision engine, not a generic chatbot and not a frontend app. It is designed to sit behind a UI such as Lovable, accept free-text natural language hiring prompts, resolve candidate data from a live Firestore catalog, and return a fully inspectable decision payload.

The central idea is that a leadership hiring or placement decision should be modeled as a changing system state:

- business scenario
- role priorities
- candidate evidence
- sourcing options
- team context
- decision constraints

When that state changes, the backend should recompute the decision instead of pretending the original JD and ranking are still valid.

## What The Backend Actually Does

For every run, the system can:

- interpret a business scenario and convert it into structured scenario signals
- adapt the role or JD to reflect the current operating context
- evaluate candidates with deterministic scorecards instead of opaque free-text judgment
- recommend an internal, external, or blended sourcing strategy
- rank the candidate pool under the new scenario
- generate an explainable recommendation with traceable trade-offs
- persist the full run, output, and trace to Firestore

The backend handles both decision computation and decision traceability, not just API formatting.

## Why This Repo Is Technically Interesting

The repo is more than a single-prompt "AI endpoint."

- It uses Google ADK as an explicit multi-agent orchestration layer, so the workflow is visible and extensible.
- It separates deterministic scoring logic from LLM interpretation, which makes the system more defensible and auditable.
- It supports both structured request execution and natural-language intake, so a frontend can choose between form-based and chat-based interaction.
- It hydrates candidate records from Firestore in real time, so the decision run can use a live profile catalog rather than only inline payloads.
- It stores stage-by-stage trace events for downstream dashboards, audit views, and debugging.
- It is deployable as a real HTTPS FastAPI service on Cloud Run rather than a localhost-only prototype.

## Architecture At A Glance

The system is easiest to read as a set of connected layers rather than just a list of agents.

Experience layer:

1. Lovable or any other frontend sends free-text or structured requests to the API.
2. Swagger and other REST clients can hit the same endpoints directly for testing.
3. ADK Web gives a local developer view of the same multi-agent runtime.

Google Cloud and deployment layer:

1. The repo is packaged with the `Dockerfile` and `cloudbuild.yaml`.
2. Cloud Build builds the container image.
3. Artifact Registry stores the built image.
4. Cloud Run hosts the deployed FastAPI service as `decision-twin-backend`.

Application runtime layer:

1. FastAPI + Uvicorn expose the REST API.
2. The deployed ADK root agent is `decision_twin_orchestrator`.
3. Python services handle intake normalization, deterministic scoring, sourcing logic, candidate catalog access, open-role storage, and persistence.

Agent orchestration layer:

Infrastructure wrappers:

1. Input Gateway Agent
2. Intake Agent
3. Readiness Gate Agent
4. Response Builder Agent

Core decision intelligence:

1. Scenario Agent
2. JD Adaptation Agent
3. Deterministic Scoring Agent
4. Deterministic Sourcing Strategy Agent
5. Candidate Evaluation Agent
6. Decision Agent

Model path:

1. LLM-capable agents call LiteLLM.
2. LiteLLM routes those calls through OpenRouter.
3. OpenRouter serves the configured model used by the workflow.

Data layer:

1. Firestore DB stores the candidate catalog.
2. Firestore DB stores open leadership requisitions.
3. Firestore DB stores decision runs.
4. Firestore DB stores artifacts and trace events for audit and dashboard views.

The important architectural split is still:

- deterministic Python computes scorecards and sourcing strategy
- LLM agents interpret those structured outputs and explain the decision
- Firestore stores the candidate catalog, open-role records, run payloads, and trace history

Details on each agent and its tool set are documented in [Agent And Tool Responsibilities](#agent-and-tool-responsibilities).

## Architecture Diagram

```mermaid
flowchart LR
    classDef client fill:#E8F0FE,stroke:#1A73E8,color:#174EA6,stroke-width:1px;
    classDef gcp fill:#F1F3F4,stroke:#5F6368,color:#202124,stroke-width:1px;
    classDef runtime fill:#FEF7E0,stroke:#F9AB00,color:#8A4700,stroke-width:1px;
    classDef agent fill:#E6F4EA,stroke:#34A853,color:#137333,stroke-width:1px;
    classDef service fill:#F3E8FD,stroke:#A142F4,color:#681DA8,stroke-width:1px;
    classDef data fill:#E8EAED,stroke:#5F6368,color:#202124,stroke-width:1px;
    classDef external fill:#FCE8E6,stroke:#EA4335,color:#A50E0E,stroke-width:1px;

    subgraph Clients["Experience Layer"]
        direction TB
        Lovable["Lovable frontend<br/>chat, ranking, dashboard"]
        Docs["Swagger / API clients<br/>REST testing and docs"]
        AdkWeb["ADK Web<br/>local developer UI"]
    end

    subgraph GCP["Google Cloud Project"]
        subgraph Delivery["Build + Deployment Path"]
            direction TB
            Repo["Repo source<br/>Dockerfile + cloudbuild.yaml"]
            CloudBuild["Cloud Build"]
            Registry["Artifact Registry"]
            Repo --> CloudBuild --> Registry
        end

        subgraph CloudRun["Cloud Run service<br/>decision-twin-backend"]
            direction TB
            API["FastAPI + Uvicorn<br/>REST endpoints"]

            subgraph ADK["Google ADK runtime<br/>root: decision_twin_orchestrator"]
                direction LR
                Root["decision_twin_orchestrator"]
                Gateway["input_gateway_agent"]
                Intake["intake_agent"]
                Gate["readiness_gate_agent"]

                subgraph Team["decision_analysis_team"]
                    direction LR
                    Scenario["scenario_agent"]
                    JD["jd_adaptation_agent"]
                    Score["deterministic_scoring_agent"]
                    Source["sourcing_strategy_agent"]
                    EvalSup["candidate_evaluation_supervisor_agent"]
                    Eval["candidate_evaluation_agent"]
                    Decide["decision_agent"]
                end

                Response["response_builder_agent"]
                Root --> Gateway --> Intake --> Gate --> Scenario --> JD --> Score --> Source --> EvalSup --> Eval --> Decide --> Response
            end

            subgraph Services["Python services + adapters"]
                direction TB
                IntakeSvc["DecisionIntakeService"]
                ScoreSvc["CandidateScoringService"]
                SourceSvc["SourcingStrategyService"]
                CatalogSvc["CandidateCatalogService"]
                OpenRoleSvc["OpenRoleService"]
                PersistSvc["Firestore persistence"]
                Lite["LiteLLM"]
            end
        end

        subgraph FirestoreZone["Firestore DB"]
            direction TB
            CatalogTable[(candidate_catalog)]
            OpenRolesTable[(open_roles)]
            RunsTable[(decision_runs)]
            TraceTable[(artifacts + trace_events)]
        end
    end

    subgraph Models["External model path"]
        OpenRouter["OpenRouter"]
        Model["Configured model"]
    end

    Lovable --> API
    Docs --> API
    AdkWeb -. local visualization .-> Root
    Registry --> CloudRun
    API --> Root

    Intake --> IntakeSvc
    Score --> ScoreSvc
    Source --> SourceSvc
    API --> CatalogSvc
    API --> OpenRoleSvc
    CatalogSvc --> CatalogTable
    OpenRoleSvc --> OpenRolesTable
    Response --> PersistSvc
    PersistSvc --> RunsTable
    PersistSvc --> TraceTable

    Scenario -. LLM call .-> Lite
    JD -. LLM call .-> Lite
    Eval -. LLM call .-> Lite
    Decide -. LLM call .-> Lite
    Lite --> OpenRouter --> Model

    class Lovable,Docs,AdkWeb client
    class Repo,CloudBuild,Registry gcp
    class API runtime
    class Root,Gateway,Intake,Gate,Response,Scenario,JD,Score,Source,EvalSup,Eval,Decide agent
    class IntakeSvc,ScoreSvc,SourceSvc,CatalogSvc,OpenRoleSvc,PersistSvc,Lite service
    class CatalogTable,OpenRolesTable,RunsTable,TraceTable data
    class OpenRouter,Model external
```

## Example Natural-Language Run

This example shows how a free-text hiring prompt moves through the system and becomes a structured decision artifact.

Example prompt:

```text
We need an SVP Battery JV Integration for Europe. The business context is a politically sensitive battery joint-venture integration with a 9-month window, major partner-governance risk, and pressure to accelerate launch readiness without breaking operational continuity. Our current leadership team is strong in plant operations but weak in external-partner governance and cross-border integration. Start with Nora Weiss, an internal governance-heavy integration leader; Adrian Vale, an external battery JV operator with launch and ramp-up experience; and Sofia Marin, an internal transformation leader with stronger speed credentials but weaker partner-management depth. Keep shortlist size to three, prefer continuity if fit is close, and recommend whether we should stay internal-first or run a blended search.
```

This is a starter prompt, not a fixed format. You can add extra role context, team gaps, constraints, or JD detail in natural language, and the files under [decision_twin/examples/natural_language](decision_twin/examples/natural_language) show the kinds of extra context the workflow can absorb.

This prompt is more complex than a simple JD-match request because it includes:

- business urgency and time horizon
- operating continuity risk
- team-composition gaps
- internal-versus-external sourcing tension
- multiple candidate archetypes
- an explicit shortlist and sourcing decision

What the user experience looks like:

```text
User:
  We need an SVP Battery JV Integration for Europe...

Decision Twin:
  - builds a runnable request draft
  - resolves candidate and scenario context
  - scores the candidate pool
  - recommends sourcing strategy
  - returns ranking, trade-offs, briefing, and trace
```

How values move across stages:

```mermaid
flowchart LR
    Prompt["Natural-language prompt"] --> Draft["Intake draft<br/>role, scenario, constraints,<br/>candidate hints"]
    Draft --> Request["DecisionRunRequest<br/>validated structured payload"]
    Request --> ScenarioOut["scenario_analysis<br/>urgency, continuity,<br/>risk, regional complexity"]
    ScenarioOut --> RoleOut["adapted_role<br/>shifted priorities +<br/>competency weights"]
    RoleOut --> Scores["score_cards<br/>fit score + breakdowns"]
    Scores --> Sourcing["sourcing_strategy<br/>internal vs external vs blended"]
    Scores --> Narratives["candidate_evaluations<br/>strengths, risks, evidence"]
    Sourcing --> Decision["final decision<br/>ranking, shortlist,<br/>recommendation"]
    Narratives --> Decision
    Decision --> Stored["Firestore<br/>run, artifacts, trace"]
    Decision --> ResponseOut["API response<br/>frontend-ready JSON"]
```

Stage-by-stage data movement:

| Stage | Main input | Main output | Why it matters |
| --- | --- | --- | --- |
| Intake | Free-text prompt | Request draft | Converts chat into something the workflow can reason over |
| Request validation | Draft | `DecisionRunRequest` | Locks the run into a stable schema |
| Scenario analysis | Scenario + team context | `scenario_analysis` | Makes urgency, transformation pressure, and continuity explicit |
| JD adaptation | Base role + scenario signals | `adapted_role` | Reweights the role against the live business context |
| Deterministic scoring | Adapted role + candidate evidence | `score_cards` | Produces inspectable, repeatable ranking math |
| Sourcing strategy | Score cards + constraints | `sourcing_strategy` | Chooses internal, external, or blended search posture |
| Candidate evaluation | Score cards + evidence bundles | `candidate_evaluations` | Adds narrative interpretation without replacing the score |
| Decision synthesis | Rankings + sourcing + constraints | `final_recommendation` and `explanation_summary` | Produces the decision that the UI presents |
| Persistence | Full run state | Firestore records | Makes the run auditable and dashboard-ready |

What the frontend receives back:

```json
{
  "run_id": "88482420-8baf-40a2-96ec-18363bcd301a",
  "status": "completed",
  "scenario_analysis": {
    "summary": "The decision sits in a high-stakes battery JV integration with strong partner-governance risk, elevated launch pressure, and a real need to preserve continuity across European operations.",
    "signals": {
      "urgency": 0.82,
      "transformation_pressure": 0.88,
      "continuity_need": 0.84,
      "operational_risk": 0.79,
      "regional_complexity": 0.86
    }
  },
  "adapted_role": {
    "adapted_role_summary": "Lead European battery JV integration with emphasis on partner governance, launch readiness, operational continuity, and cross-border coordination.",
    "adapted_priorities": [
      "Strengthen partner-governance discipline",
      "Protect operational continuity during integration",
      "Accelerate launch readiness without destabilizing the core business"
    ]
  },
  "sourcing_strategy": {
    "recommended_strategy": "blended",
    "recommendation_label": "Internal-first with external hedge",
    "summary": "The strongest internal operator is credible enough to anchor the shortlist, but the scenario still justifies keeping one external JV specialist active as a hedge.",
    "option_scorecards": [
      {
        "channel": "internal",
        "overall_score": 78.4
      },
      {
        "channel": "external",
        "overall_score": 71.2
      },
      {
        "channel": "blended",
        "overall_score": 83.1
      }
    ]
  },
  "candidate_evaluations": [
    {
      "candidate_id": "cand-001",
      "candidate_name": "Nora Weiss",
      "source": "internal",
      "fit_score": 81.9,
      "strengths": [
        "strong partner-governance discipline",
        "high continuity value",
        "credible cross-functional stakeholder management"
      ],
      "risks_or_gaps": [
        "less aggressive launch tempo than the strongest external operator"
      ],
      "decision_note": "Best fit for leading an internal-first shortlist under a continuity-sensitive integration scenario."
    },
    {
      "candidate_id": "cand-002",
      "candidate_name": "Adrian Vale",
      "source": "external",
      "fit_score": 76.4,
      "strengths": [
        "deep battery JV operating experience",
        "strong launch-ramp exposure",
        "external partner credibility"
      ],
      "risks_or_gaps": [
        "higher onboarding and continuity risk"
      ],
      "decision_note": "High-value external hedge if governance risk escalates or internal consensus weakens."
    },
    {
      "candidate_id": "cand-003",
      "candidate_name": "Sofia Marin",
      "source": "internal",
      "fit_score": 72.8,
      "strengths": [
        "strong transformation speed",
        "internal network and execution familiarity"
      ],
      "risks_or_gaps": [
        "weaker direct partner-management depth"
      ],
      "decision_note": "Useful shortlist option, but less complete than the lead candidate for this specific JV-heavy context."
    }
  ],
  "ranking": [
    {
      "rank": 1,
      "candidate_id": "cand-001",
      "candidate_name": "Nora Weiss",
      "fit_score": 81.9,
      "rationale": "Best balance of governance, continuity, and stakeholder discipline."
    },
    {
      "rank": 2,
      "candidate_id": "cand-002",
      "candidate_name": "Adrian Vale",
      "fit_score": 76.4,
      "rationale": "Best external hedge due to JV depth and launch readiness."
    },
    {
      "rank": 3,
      "candidate_id": "cand-003",
      "candidate_name": "Sofia Marin",
      "fit_score": 72.8,
      "rationale": "Strong internal operator, but weaker on partner-governance depth."
    }
  ],
  "tradeoffs": [
    {
      "title": "Continuity vs external specialization",
      "summary": "Nora Weiss offers lower transition risk, while Adrian Vale brings stronger direct JV operating depth."
    },
    {
      "title": "Governance discipline vs transformation tempo",
      "summary": "Sofia Marin improves speed but is less complete on partner-facing governance."
    }
  ],
  "final_recommendation": "Advance Nora Weiss as the lead candidate, keep Adrian Vale active as an external hedge, and run a blended shortlist of three rather than a pure internal-only search.",
  "explanation_summary": "The scenario rewards continuity and partner-governance discipline slightly more than pure transformation speed, but the launch-risk profile is high enough that a blended search remains the most defensible sourcing posture.",
  "shortlisted_candidate_ids": [
      "cand-001",
      "cand-002",
      "cand-003"
  ],
  "trace_events": [
    {
      "stage": "scenario_analysis",
      "event_type": "stage_output"
    },
    {
      "stage": "jd_adaptation",
      "event_type": "stage_output"
    },
    {
      "stage": "deterministic_scoring",
      "event_type": "stage_output"
    },
    {
      "stage": "sourcing_strategy",
      "event_type": "stage_output"
    },
    {
      "stage": "decision",
      "event_type": "stage_output"
    }
  ],
  "trace_metadata": {
    "workflow_version": "decision_twin_mvp_v1",
    "model": "openrouter/nvidia/nemotron-3-nano-30b-a3b:free",
    "persistence_backend": "firestore"
  }
}
```

Natural-language example assets kept in the repo:

- Quick prompt: [decision_twin/examples/chat_prompt.txt](decision_twin/examples/chat_prompt.txt)
- Battery JV scenario: [decision_twin/examples/natural_language/01_battery_jv_integration.txt](decision_twin/examples/natural_language/01_battery_jv_integration.txt)
- Quality recovery scenario: [decision_twin/examples/natural_language/02_quality_recovery.txt](decision_twin/examples/natural_language/02_quality_recovery.txt)
- Supplier disruption scenario: [decision_twin/examples/natural_language/03_supplier_disruption.txt](decision_twin/examples/natural_language/03_supplier_disruption.txt)
- Sample role/JD: [decision_twin/examples/natural_language/role_jd_battery_jv.txt](decision_twin/examples/natural_language/role_jd_battery_jv.txt)
- Candidate catalog fixture: [decision_twin/examples/benchmark/candidate_catalog_540.json](decision_twin/examples/benchmark/candidate_catalog_540.json)
- Open-role payload example: [decision_twin/examples/open_role_payload.json](decision_twin/examples/open_role_payload.json)

## End-To-End Decision Flow

The normal full run path is:

1. accept structured JSON or a natural-language prompt
2. build or validate a runnable `DecisionRunRequest`
3. extract scenario signals
4. adapt role priorities and competency weights
5. score candidates deterministically
6. compute sourcing strategy deterministically
7. add narrative interpretation and trade-off language
8. assemble the final ranked recommendation
9. persist the run, artifacts, and trace to Firestore
10. return a frontend-ready JSON response

## Core Capabilities

- FastAPI service ready for public HTTPS deployment
- Google ADK multi-agent workflow with visible specialist stages
- LiteLLM + OpenRouter model access
- Firestore persistence for runs, traces, and the candidate catalog
- Natural-language ADK Web flow for local testing
- REST APIs for a frontend or dashboard, with natural-language intake and structured payload support
- Natural-language REST intake that can convert a prompt into a runnable request
- 540-profile synthetic candidate catalog plus a small natural-language prompt library

## Detailed Architecture

There are three practical architectural layers in the system.

Control layer:

1. accept structured JSON or free text
2. normalize the request
3. check whether the request is runnable
4. expose either a preview or a final response contract

Decision layer:

1. Scenario Agent extracts scenario signals
2. JD Adaptation Agent converts those signals into shifted role priorities
3. Deterministic Scoring Agent computes candidate scorecards
4. Deterministic Sourcing Strategy Agent evaluates internal vs external vs blended options
5. Candidate Evaluation Agent adds narrative evidence and trade-off language
6. Decision Agent assembles the ranked recommendation and explanation

Data layer:

1. Firestore candidate catalog stores live candidate profiles
2. Firestore open-role collections store UI-managed executive requisitions
3. Firestore run collections store inputs, outputs, and trace artifacts
4. frontend or dashboard clients read the final response, briefing, and trace views from the API

What makes the backend more than a model wrapper:

- the orchestration layer makes agent boundaries explicit
- the scoring layer is deterministic and inspectable
- the storage layer preserves the decision as a durable artifact

## Agent And Tool Responsibilities

The current workflow contains both true reasoning agents and infrastructure agents. The infrastructure agents move data, guard execution, or format output. The decision agents either use LLM reasoning with tools or run deterministic scoring code.

### Root Orchestration Agents

| Agent | Type | What it does | Tools |
| --- | --- | --- | --- |
| `input_gateway_agent` | Custom ADK agent | Detects when the incoming message is already a valid `DecisionRunRequest` JSON payload and fast-tracks it into workflow state. | None |
| `intake_agent` | LLM agent | Handles chat-style intake, updates the draft request, and asks follow-up questions only when essential context is missing. | `get_current_request_draft`, `apply_request_patch`, `build_request_preview` |
| `readiness_gate_agent` | Custom ADK agent | Stops execution if the conversational draft is not yet runnable. It is control logic, not decision logic. | None |
| `response_builder_agent` | Custom ADK agent | Assembles the final API payload returned to ADK Web or other consumers. It is formatting and packaging logic. | None |

### Core Decision Agents

| Agent | Type | What it does | Tools |
| --- | --- | --- | --- |
| `scenario_agent` | LLM agent | Interprets the business context and extracts scenario signals such as urgency, transformation pressure, continuity need, risk, and regional complexity. | `get_business_context_snapshot`, `derive_scenario_signal_hints`, `summarize_candidate_pool` |
| `jd_adaptation_agent` | LLM agent | Reweights the role based on the scenario and produces an adapted role summary, priorities, and competency weights. | `get_role_baseline`, `get_scenario_priority_nudges`, `recommend_competency_weight_shifts` |
| `deterministic_scoring_agent` | Custom ADK agent | Computes candidate scorecards in Python from structured evidence. It is a deterministic stage, not an LLM stage. | None |
| `sourcing_strategy_agent` | Custom ADK agent | Computes internal vs external vs blended sourcing guidance using deterministic scoring, constraints, and team context. | None |
| `candidate_evaluation_agent` | LLM agent | Converts deterministic scorecards into evidence-backed narrative evaluations for each candidate. | `get_candidate_score_cards`, `get_candidate_evidence_bundle`, `compare_candidate_tradeoffs` |
| `candidate_evaluation_supervisor_agent` | Custom ADK agent | Wraps the candidate evaluation step and retries once if too few candidate narratives are produced. | None |
| `decision_agent` | LLM agent | Produces the final shortlist logic, trade-offs, and recommendation using ranked candidates, sourcing strategy, and constraints. | `get_ranked_candidate_pack`, `build_tradeoff_matrix`, `check_constraint_alignment`, `get_sourcing_strategy_snapshot` |

### Tool Explanations

The tools stay narrow. They do not perform the final reasoning themselves; they expose grounded state so the LLM agents can reason with structured context instead of guessing.

Intake tools:

- `get_current_request_draft`: returns the current draft, missing fields, and readiness state.
- `apply_request_patch`: updates one part of the draft without forcing the model to rewrite the full request.
- `build_request_preview`: validates the draft, applies safe defaults, and tells the workflow whether it is runnable.

Scenario tools:

- `get_business_context_snapshot`: returns role, scenario, team, and candidate context in one bundle.
- `derive_scenario_signal_hints`: adds deterministic keyword-based hints for urgency, transformation pressure, continuity, and risk.
- `summarize_candidate_pool`: gives the scenario stage a compact view of the available talent pool.

JD adaptation tools:

- `get_role_baseline`: exposes the original unadapted role definition.
- `get_scenario_priority_nudges`: translates scenario signals into human-readable priority shifts.
- `recommend_competency_weight_shifts`: suggests which competencies should increase, hold, or decrease under the scenario.

Candidate evaluation tools:

- `get_candidate_score_cards`: exposes deterministic scorecards for the whole candidate pool.
- `get_candidate_evidence_bundle`: combines candidate evidence, adapted role context, and the corresponding scorecard.
- `compare_candidate_tradeoffs`: computes direct deltas between candidates on fit, speed, continuity, and evidence quality.

Decision tools:

- `get_ranked_candidate_pack`: returns ranked scorecards plus merged candidate material and constraints.
- `build_tradeoff_matrix`: constructs a compact comparison matrix across the top-ranked candidates.
- `check_constraint_alignment`: verifies whether the shortlist matches sourcing and shortlist constraints.
- `get_sourcing_strategy_snapshot`: exposes the deterministic internal/external/blended recommendation to the final decision stage.

## Current API

- `GET /health`
- `GET /api/v1/candidates`
- `GET /api/v1/candidates/{candidate_id}`
- `GET /api/v1/open-roles`
- `GET /api/v1/open-roles/{requisition_id}`
- `POST /api/v1/open-roles`
- `PUT /api/v1/open-roles/{requisition_id}`
- `DELETE /api/v1/open-roles/{requisition_id}`
- `POST /api/v1/decision/run`
- `POST /api/v1/decision/preview-natural-language`
- `POST /api/v1/decision/run-natural-language`
- `GET /api/v1/decision/runs`
- `GET /api/v1/decision/run/{run_id}`
- `GET /api/v1/decision/run/{run_id}/briefing`
- `GET /api/v1/decision/run/{run_id}/trace`
- `POST /api/v1/decision/compare`

## Firestore data model

This repo is now Firestore-first. Supabase has been removed.

Collections:

- `decision_twin_candidate_catalog`
  Stores the 540 benchmark profiles and any future candidate records.
- `decision_twin_open_roles`
  Stores UI-managed open requisitions, including role, scenario, team context, constraints, and optional inline candidates.
- `decision_twin_decision_runs`
  Stores top-level run metadata.

Per-run subcollections:

- `artifacts`
  - `input_payload`
  - `output_payload`
  - `trace_metadata`
- `trace_events`
  One document per stage/event.

This gives you:

- durable run history
- durable trace logs
- durable open-role / requisition storage
- catalog-backed candidate hydration
- dashboard-friendly retrieval

## Candidate catalog flow

The candidate catalog can now be the source of truth for run requests.

How it works:

1. Seed the 540-profile dataset into Firestore.
2. Call `GET /api/v1/candidates` to browse/search the catalog.
3. Call `POST /api/v1/decision/run` with `candidate_ids` instead of full inline candidate objects, or call `POST /api/v1/decision/run-natural-language` with a prompt.
4. The backend hydrates the candidate records from Firestore in real time before scoring.

Relevant files:

- Catalog fixture: [decision_twin/examples/benchmark/candidate_catalog_540.json](decision_twin/examples/benchmark/candidate_catalog_540.json)
- Catalog service: [decision_twin/app/services/candidate_catalog.py](decision_twin/app/services/candidate_catalog.py)
- Catalog routes: [decision_twin/app/api/routes/candidates.py](decision_twin/app/api/routes/candidates.py)
- Firestore seed script: [decision_twin/scripts/seed_firestore_candidate_catalog.py](decision_twin/scripts/seed_firestore_candidate_catalog.py)
- Natural-language prompt library: [decision_twin/examples/natural_language](decision_twin/examples/natural_language)

## Setup, Testing, and Deployment

The operational guide has been split out so this README stays focused on the backend itself.

Use [docs/SETUP.md](docs/SETUP.md) for:

- starting from scratch in a new GCP project
- environment variable setup
- local development and testing
- ADK Web usage
- Firestore catalog seeding
- natural-language prompt examples and candidate catalog setup
- Cloud Run deployment
- GitHub-safe publishing steps

## Repo structure

```text
decision_twin/
  agent.py
  app/
    api/
    agents/
    core/
    db/
    llm/
    orchestration/
    policies/
    schemas/
    services/
    tools/
    utils/
  examples/
  prompts/
  scripts/
  tests/
deploy/
  cloudrun.env.example.yaml
cloudbuild.yaml
Dockerfile
requirements.txt
requirements-dev.txt
.env.example
```

## Notes

- The service is stateless at the app layer.
- Firestore is the durable backend for both run history and the candidate catalog.
- If you run with `PERSISTENCE_BACKEND=memory`, the app still works locally, and the in-memory catalog falls back to the benchmark fixture file.
- Future scaffolds remain for decision memory, stress testing, and counterfactual simulation.

## References used while aligning the implementation

- Google ADK multi-agent docs: https://google.github.io/adk-docs/agents/multi-agents/
- Google ADK Web docs: https://google.github.io/adk-docs/runtime/web-interface/
- LiteLLM docs: https://docs.litellm.ai/
- OpenRouter API docs: https://openrouter.ai/docs/api-reference
