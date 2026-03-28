# Decision Twin Backend

Decision Twin is a multi-agent, explainable decision intelligence backend for leadership hiring and placement. It ingests a business scenario, adapts role priorities dynamically, evaluates candidates against the changed context, recommends an internal-vs-external sourcing strategy, and returns a ranked recommendation with structured reasoning and traceable trade-offs.

## What this repo contains

- FastAPI service ready for public HTTPS use behind Google Cloud Run
- Google ADK-based multi-agent coordinator plus specialist workflow
- LiteLLM bridge for non-Google model access
- OpenRouter model connectivity via environment variables
- Supabase persistence for runs, inputs, outputs, and trace events
- Structured JSON APIs for a separate frontend
- Natural-language briefing and dashboard-trace views on top of stored runs
- Benchmark fixtures with 540 synthetic profiles and six runnable scenario packs

## MVP workflow

The backend now runs a layered multi-agent system with a clear split between infrastructure and core decision intelligence.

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

The root app is still controlled with ADK workflow agents, but it is no longer JSON-only. In ADK Web you can describe the role, scenario, and candidates in normal chat, the Intake Agent will build a draft request, and the infrastructure gate will pause the workflow until enough context exists to run. The scoring layer remains intentionally deterministic. Numeric fit scores and sourcing-strategy scores are computed in code from structured evidence and scenario-adjusted weights, while LLM agents handle semantic interpretation and explanation.

## Flow and tools

There are two nested flows:

- Infrastructure flow: `input_gateway_agent -> intake_agent -> readiness_gate_agent -> decision_analysis_team -> response_builder_agent`
- Core analysis flow: `scenario_agent -> jd_adaptation_agent -> deterministic_scoring_agent -> sourcing_strategy_agent -> candidate_evaluation_supervisor_agent -> decision_agent`

Tool map:

- `intake_agent`: `get_current_request_draft`, `apply_request_patch`, `build_request_preview`
- `scenario_agent`: `get_business_context_snapshot`, `derive_scenario_signal_hints`, `summarize_candidate_pool`
- `jd_adaptation_agent`: `get_role_baseline`, `get_scenario_priority_nudges`, `recommend_competency_weight_shifts`
- `sourcing_strategy_agent`: deterministic code stage that scores internal, external, and blended sourcing across speed, cost, risk, and pipeline strength
- `candidate_evaluation_agent`: `get_candidate_score_cards`, `get_candidate_evidence_bundle`, `compare_candidate_tradeoffs`
- `decision_agent`: `get_ranked_candidate_pack`, `get_sourcing_strategy_snapshot`, `build_tradeoff_matrix`, `check_constraint_alignment`
- `deterministic_scoring_agent`, `readiness_gate_agent`, and `response_builder_agent`: code/infrastructure agents, not LLM decision thinkers
- Sourcing strategy is also deterministic on purpose, so the recommendation stays inspectable and stable under repeated runs.
- Candidate evaluation is wrapped by a small supervisor that retries once if it returns fewer narratives than candidates.

Decision logic split:

- Deterministic code computes candidate fit score cards and sourcing-strategy scorecards.
- LLM agents interpret those structured outputs into narratives, trade-offs, and boardroom-ready language.
- The response assembler packages the final API-safe JSON, trace events, and presentation-friendly artifacts.

Tool behavior:

- For `LlmAgent` stages, the model chooses whether and when to call attached tools.
- We strongly instruct required tool usage in prompts, but this implementation does not hard-force tool calls.
- That means a run can still complete even if an LLM stage under-uses its tools, as long as the downstream schema remains valid.

Run-health guide:

- Healthy: scenario analysis, adapted role, score cards, and decision output are present, and candidate narratives match the number of score cards.
- Degraded but completed: an LLM stage returns partial output, optional tool calls are skipped, or candidate narratives are empty and the system backfills final evaluations from deterministic defaults.
- Failed: a required stage output is missing or cannot be validated against its schema.

The API `trace_events` now include `_stage_health` so you can spot healthy vs degraded stages quickly.

Sourcing-strategy note:

- `risk_score` is expressed as risk control or safety. Higher is better.
- The sourcing stage evaluates three options: `internal`, `external`, and `blended`.
- `blended` means internal-first execution with a parallel external hedge, not a vague split-the-difference recommendation.

Heuristic policy location:

- Fixed scoring lexicons now live in `decision_twin/app/policies/heuristics.py` instead of being embedded directly in the scoring service.

## Hackathon coverage

Covered well right now:

- `01 Speed vs. Right Hire`: deterministic scoring plus trade-off explanations explicitly compare urgency, continuity, and fit
- `02 Dynamic JD Adaptation`: the role/JD is reweighted from scenario signals before candidate scoring
- `05 Internal vs. External Hire`: deterministic sourcing strategy now evaluates internal, external, and blended lanes using speed, cost, risk, and pipeline strength
- `04 Scenario-Based Ranking`: ranking changes based on scenario analysis and adapted priorities
- `Example Multi-Agent Decision Flow`: the repo shows an explicit ADK multi-agent pipeline end to end

Partially covered:

- `07 We have a better idea`: the Decision Twin framing unifies multiple BMW sub-tracks into one scenario-aware decision engine

Intentionally not claimed yet:

- `03 Leadership Personality Fit`: not implemented because the current product direction avoids weak or unverifiable personality science
- `06 Leadership Combination Impact`: not implemented yet; this would need team-pairing or multi-seat simulation logic

## Stack

- Python 3.12-compatible codebase, aligned with the requested Python 3.11+ target
- FastAPI
- Pydantic
- Uvicorn
- Google ADK
- LiteLLM
- OpenRouter
- Supabase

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
    schemas/
    services/
    tools/
    utils/
  examples/
  prompts/
  sql/
  tests/
Dockerfile
requirements.txt
requirements-dev.txt
.env.example
```

## API endpoints

- `GET /health`
- `POST /api/v1/decision/run`
- `GET /api/v1/decision/run/{run_id}`
- `GET /api/v1/decision/run/{run_id}/briefing`
- `GET /api/v1/decision/run/{run_id}/trace`
- `POST /api/v1/decision/compare`

Response surfaces:

- `/run` returns the full structured decision payload including `scenario_analysis`, `adapted_role`, `sourcing_strategy`, `candidate_evaluations`, `ranking`, `tradeoffs`, and `trace_*`.
- `/run/{run_id}/briefing` returns a natural-language executive briefing for readouts or lightweight UI panels.
- `/run/{run_id}/trace` returns a dashboard-friendly stage-by-stage trace with health markers and payload snapshots.

## Environment variables

Copy `.env.example` and set:

- `OPENROUTER_API_KEY`
- `OPENROUTER_MODEL`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

Optional:

- `OPENROUTER_API_BASE`
- `OPENROUTER_SITE_URL`
- `OPENROUTER_APP_NAME`
- `CORS_ALLOW_ORIGINS`
- `LOG_LEVEL`

## Local development

Install dependencies:

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

Run the service:

```bash
uvicorn decision_twin.app.main:app --reload --host 0.0.0.0 --port 8080
```

## ADK Web local visualization

This repo is now shaped so plain `adk web` from the repo root works naturally.

From the repo root, run:

```bash
adk web
```

Then open:

```text
http://127.0.0.1:8000
```

In the ADK Web UI:

1. Select the `decision_twin` app.
2. Create a session.
3. Either describe the decision in normal language or paste the JSON from [decision_twin/examples/decision_run_request.json](decision_twin/examples/decision_run_request.json).
4. If the intake draft is missing a core field, the app will ask a short follow-up question instead of failing.
5. Once enough context exists, it runs the full workflow automatically.

Example natural-language message:

```text
We need a VP Manufacturing Transformation for EMEA. The business situation is an urgent restructuring push across two delayed plants, so execution speed matters, but continuity and labor sensitivity matter too. Start with Anna Keller, an internal plant operations leader with turnaround experience across Germany and Poland, and Marc Dubois, an external transformation executive with strong multi-country restructuring experience. Prioritize internal candidates if the fit is close.
```

What you can inspect in ADK Web:

- the agent graph
- per-stage events
- tool calls made by the intake and specialist agents
- session state updates
- the final assembled Decision Twin JSON payload

Local ADK session data is stored under `.adk/` and is ignored by git.

If you prefer the API-only ADK runtime without the browser UI:

```bash
adk api_server
```

Run tests:

```bash
pytest
```

Run the six-scenario benchmark matrix against a local API:

```bash
python decision_twin/scripts/run_benchmark_matrix.py --base-url http://127.0.0.1:8080 --include-briefing
```

Recommended local test path:

1. Start `adk web` and test the natural-language intake flow with the prompt in `decision_twin/examples/chat_prompt.txt`.
2. Call `POST /api/v1/decision/run` with `decision_twin/examples/decision_run_request.json`.
3. Fetch `GET /api/v1/decision/run/{run_id}/briefing`.
4. Fetch `GET /api/v1/decision/run/{run_id}/trace`.
5. Run the six benchmark request packs through `decision_twin/scripts/run_benchmark_matrix.py`.

## Supabase setup

Run the SQL in [decision_twin/sql/001_init.sql](decision_twin/sql/001_init.sql) against your Supabase Postgres project.

Tables created:

- `decision_runs`
- `decision_inputs`
- `decision_outputs`
- `decision_trace_events`

## Example payloads

- Request: [decision_twin/examples/decision_run_request.json](decision_twin/examples/decision_run_request.json)
- Response: [decision_twin/examples/decision_run_response.json](decision_twin/examples/decision_run_response.json)
- Briefing view: [decision_twin/examples/decision_run_briefing.json](decision_twin/examples/decision_run_briefing.json)
- Dashboard trace view: [decision_twin/examples/decision_run_trace.json](decision_twin/examples/decision_run_trace.json)

The HTTPS backend API remains structured JSON-first for frontend integration. The chat-first intake flow is currently for ADK Web and local agent visualization.

## Benchmark fixtures

The repo now includes a larger benchmark set so you can test beyond toy examples:

- Candidate catalog with 540 synthetic leadership profiles and fully unique first/last names: [decision_twin/examples/benchmark/candidate_catalog_540.json](decision_twin/examples/benchmark/candidate_catalog_540.json)
- Scenario suite with six BMW-style scenario definitions: [decision_twin/examples/benchmark/scenario_suite.json](decision_twin/examples/benchmark/scenario_suite.json)
- Six runnable request packs with 16 candidates each: [decision_twin/examples/benchmark/benchmark_manifest.json](decision_twin/examples/benchmark/benchmark_manifest.json)
- Fixture generator: [decision_twin/scripts/generate_benchmark_fixtures.py](decision_twin/scripts/generate_benchmark_fixtures.py)
- Batch runner: [decision_twin/scripts/run_benchmark_matrix.py](decision_twin/scripts/run_benchmark_matrix.py)

Why there are both a full catalog and smaller request packs:

- The full catalog is useful for sourcing-strategy and data-volume testing.
- The live ADK ranking workflow is intentionally kept to a manageable candidate set so the LLM stages stay reliable.
- Each request pack is a scenario-specific slice from the larger catalog, which makes repeated testing realistic without turning every run into a context-window stress test.

## Cloud Run deployment

Build the container:

```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/decision-twin-backend
```

Deploy:

```bash
gcloud run deploy decision-twin-backend \
  --image gcr.io/PROJECT_ID/decision-twin-backend \
  --platform managed \
  --region REGION \
  --allow-unauthenticated \
  --set-env-vars OPENROUTER_API_KEY=YOUR_KEY,OPENROUTER_MODEL=openrouter/nvidia/nemotron-3-nano-30b-a3b:free,SUPABASE_URL=YOUR_SUPABASE_URL,SUPABASE_SERVICE_ROLE_KEY=YOUR_SERVICE_ROLE_KEY
```

Cloud Run uses the `Dockerfile` startup command:

```bash
uvicorn decision_twin.app.main:app --host 0.0.0.0 --port ${PORT:-8080}
```

## Notes

- The service is stateless at the application layer; persistence lives in Supabase.
- If Supabase credentials are missing, the app falls back to an in-memory repository for local development and tests.
- Future scaffolds are included for decision memory, stress testing, and counterfactual simulation.

## References used while aligning the implementation

- Google ADK multi-agent tutorial: https://google.github.io/adk-docs/tutorials/agent-team/
- Google ADK source repo: https://github.com/google/adk-python
- LiteLLM docs: https://docs.litellm.ai/
- OpenRouter chat completion API: https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request
