# Decision Twin Backend

Decision Twin is a multi-agent, explainable decision intelligence backend for leadership hiring and placement. It ingests a business scenario, adapts role priorities dynamically, evaluates candidates against the changed context, recommends an internal-vs-external sourcing strategy, and returns a ranked recommendation with structured reasoning and traceable trade-offs.

## Start here from scratch

If you are setting this project up from zero in your own Google Cloud project, this is the shortest safe path:

1. Clone the repo.
2. Create and activate a virtual environment.
3. Copy [`.env.example`](./.env.example) to `.env`.
4. Put your own `OPENROUTER_API_KEY` and `GOOGLE_CLOUD_PROJECT` into `.env`.
5. Install dependencies with `pip install -r requirements.txt` and `pip install -r requirements-dev.txt`.
6. Authenticate with Google Cloud: `gcloud auth login` and `gcloud auth application-default login`.
7. Select your project with `gcloud config set project YOUR_PROJECT_ID`.
8. Enable Firestore, Cloud Run, Cloud Build, and Artifact Registry.
9. Create the Firestore database.
10. Seed the candidate catalog with [seed_firestore_candidate_catalog.py](decision_twin/scripts/seed_firestore_candidate_catalog.py).
11. Run the API locally and test it with the example JSON files in [decision_twin/examples](decision_twin/examples).
12. Copy [deploy/cloudrun.env.example.yaml](deploy/cloudrun.env.example.yaml) to `deploy/cloudrun.env.yaml`, fill in your own values, then deploy to Cloud Run.

If you follow the README sections below in order, you can go from clone to live deployment without adding any extra services beyond OpenRouter and GCP.

## Files you are expected to edit

These are the normal files each new user should copy or edit:

- [`.env.example`](./.env.example)
  Copy to `.env` for local runs.
- [deploy/cloudrun.env.example.yaml](deploy/cloudrun.env.example.yaml)
  Copy to `deploy/cloudrun.env.yaml` for Cloud Run deployment.
- [decision_twin/examples/decision_run_request.json](decision_twin/examples/decision_run_request.json)
  Inline-candidate sample request.
- [decision_twin/examples/decision_run_request_catalog.json](decision_twin/examples/decision_run_request_catalog.json)
  Firestore catalog-backed sample request using `candidate_ids`.
- [decision_twin/examples/decision_run_natural_language_request.json](decision_twin/examples/decision_run_natural_language_request.json)
  Natural-language sample request for the REST intake endpoint.
- [decision_twin/examples/benchmark/requests](decision_twin/examples/benchmark/requests)
  Six larger scenario packs you can edit for testing.
- [decision_twin/examples/benchmark/candidate_catalog_540.json](decision_twin/examples/benchmark/candidate_catalog_540.json)
  The catalog fixture you can edit and reseed into Firestore.

These example files are intentionally kept in the repo so they can be edited, reused, and versioned safely. They do not contain live secrets.

## What is in this repo

- FastAPI service ready for public HTTPS deployment
- Google ADK multi-agent workflow with visible specialist stages
- LiteLLM + OpenRouter model access
- Firestore persistence for runs, traces, and the candidate catalog
- Natural-language ADK Web flow for local testing
- JSON-first REST APIs for a frontend or dashboard
- Natural-language REST intake that can convert a prompt into a runnable request
- 540-profile synthetic benchmark catalog plus six scenario packs

## Current architecture

There are two layers in the workflow.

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

The important split is:

- deterministic Python computes scorecards and sourcing strategy
- LLM agents interpret those structured outputs and explain the decision
- Firestore stores the input, final output, and stage-by-stage trace

## Current API

- `GET /health`
- `GET /api/v1/candidates`
- `GET /api/v1/candidates/{candidate_id}`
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
- Catalog-backed run example: [decision_twin/examples/decision_run_request_catalog.json](decision_twin/examples/decision_run_request_catalog.json)

## Environment variables

Copy the root [`.env.example`](./.env.example) to `.env` for local work.

Required:

- `OPENROUTER_API_KEY`
- `PERSISTENCE_BACKEND`

Recommended:

- `OPENROUTER_MODEL`
- `GOOGLE_CLOUD_PROJECT`
- `FIRESTORE_DATABASE_ID`
- `FIRESTORE_COLLECTION_PREFIX`
- `CORS_ALLOW_ORIGINS`

Optional:

- `OPENROUTER_API_BASE`
- `OPENROUTER_SITE_URL`
- `OPENROUTER_APP_NAME`
- `LOG_LEVEL`
- `DEFAULT_SHORTLIST_SIZE`

Recommended Firestore settings:

```env
PERSISTENCE_BACKEND=firestore
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
FIRESTORE_DATABASE_ID=(default)
FIRESTORE_COLLECTION_PREFIX=decision_twin
```

## Local development

Create a venv and install dependencies:

```bash
python -m venv .venv
```

PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

Create local env:

```powershell
Copy-Item .env.example .env
```

Run the API:

```bash
uvicorn decision_twin.app.main:app --reload --host 0.0.0.0 --port 8080
```

Health check:

```bash
curl http://127.0.0.1:8080/health
```

Run tests:

```bash
pytest -q
```

Recommended first local test order:

1. Edit [decision_twin/examples/decision_run_request.json](decision_twin/examples/decision_run_request.json) if you want an inline-candidate example.
2. Edit [decision_twin/examples/decision_run_request_catalog.json](decision_twin/examples/decision_run_request_catalog.json) if you want a Firestore-backed example using `candidate_ids`.
3. Edit [decision_twin/examples/decision_run_natural_language_request.json](decision_twin/examples/decision_run_natural_language_request.json) if you want the backend to accept free text and build the structured request for you.
4. Start the API with Uvicorn.
5. Hit `GET /health`.
6. Hit `GET /api/v1/candidates?limit=5`.
7. Post one of the JSON example files to `POST /api/v1/decision/run`, post the natural-language example to `POST /api/v1/decision/run-natural-language` for a full final result, or use `POST /api/v1/decision/preview-natural-language` if you only want the structured preview and follow-up needs.
8. Fetch the stored run back through `GET /api/v1/decision/run/{run_id}`.

## ADK Web local visualization

From the repo root:

```bash
adk web
```

Open:

```text
http://127.0.0.1:8000
```

In ADK Web you can:

- describe a role/scenario/candidate pool in natural language
- inspect the agent graph
- watch tool calls and stage transitions
- inspect session state
- view the final assembled Decision Twin JSON

Example chat prompt:

```text
We need a VP Manufacturing Transformation for EMEA. The business situation is an urgent restructuring push across two delayed plants, so execution speed matters, but continuity and labor sensitivity matter too. Start with Anna Keller, an internal plant operations leader with turnaround experience across Germany and Poland, and Marc Dubois, an external transformation executive with strong multi-country restructuring experience. Prioritize internal candidates if the fit is close.
```

## GCP project setup from scratch

If you are starting with a brand-new Google Cloud project, do this once before worrying about deployment:

1. Create a Google Cloud project in the console or with `gcloud projects create YOUR_PROJECT_ID`.
2. Make sure billing or free-trial billing is attached to that project, because Cloud Run and Cloud Build require it.
3. Install the Google Cloud CLI locally.
4. Run:

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR_PROJECT_ID
```

5. Enable the required services:

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com firestore.googleapis.com
```

6. Create Firestore:

```bash
gcloud firestore databases create --location=europe-west1 --type=firestore-native
```

7. Create Artifact Registry:

```bash
gcloud artifacts repositories create decision-twin \
  --repository-format=docker \
  --location=europe-west1
```

8. Give the Cloud Run runtime identity Firestore access:

```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role="roles/datastore.user"
```

After that, the remaining steps in this README are just env setup, catalog seeding, testing, and deployment.

## Firestore setup

### 1. Enable Firestore in your GCP project

```bash
gcloud config set project YOUR_PROJECT_ID
gcloud services enable firestore.googleapis.com
gcloud firestore databases create --location=europe-west1 --type=firestore-native
```

If the database already exists, Google will say so and you can continue.

### 2. Configure local env for Firestore

Example local values:

```env
PERSISTENCE_BACKEND=firestore
GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
FIRESTORE_DATABASE_ID=(default)
FIRESTORE_COLLECTION_PREFIX=decision_twin
OPENROUTER_API_KEY=your-openrouter-key
```

### 3. Seed the 540-profile catalog into Firestore

If you want different benchmark candidates, edit [decision_twin/examples/benchmark/candidate_catalog_540.json](decision_twin/examples/benchmark/candidate_catalog_540.json) first, then run the seed command below.

From the repo root:

```bash
python decision_twin/scripts/seed_firestore_candidate_catalog.py --project YOUR_PROJECT_ID
```

That writes the candidate fixture into:

- `decision_twin_candidate_catalog`

### 4. Verify the catalog is live

List candidates:

```bash
curl "http://127.0.0.1:8080/api/v1/candidates?limit=5"
```

Get one candidate:

```bash
curl "http://127.0.0.1:8080/api/v1/candidates/cand-0041"
```

### 5. Run a decision using Firestore candidate ids

Use the catalog-backed sample:

- [decision_twin/examples/decision_run_request_catalog.json](decision_twin/examples/decision_run_request_catalog.json)

Example:

```bash
curl -X POST "http://127.0.0.1:8080/api/v1/decision/run" \
  -H "Content-Type: application/json" \
  --data @decision_twin/examples/decision_run_request_catalog.json
```

The backend will resolve `candidate_ids` from Firestore before running the workflow.

### 6. Preview a natural-language request

Use the natural-language sample:

- [decision_twin/examples/decision_run_natural_language_request.json](decision_twin/examples/decision_run_natural_language_request.json)

Example:

```bash
curl -X POST "http://127.0.0.1:8080/api/v1/decision/preview-natural-language" \
  -H "Content-Type: application/json" \
  --data @decision_twin/examples/decision_run_natural_language_request.json
```

What this endpoint does:

1. takes a free-text prompt
2. runs the ADK intake workflow
3. returns a structured `DecisionRunRequest` preview
4. tells you what is still missing if the prompt is not runnable yet

### 7. Run a full decision from natural language

Use the same natural-language sample:

- [decision_twin/examples/decision_run_natural_language_request.json](decision_twin/examples/decision_run_natural_language_request.json)

Example:

```bash
curl -X POST "http://127.0.0.1:8080/api/v1/decision/run-natural-language" \
  -H "Content-Type: application/json" \
  --data @decision_twin/examples/decision_run_natural_language_request.json
```

This endpoint returns the same full `DecisionRunResponse` shape as `POST /api/v1/decision/run`, so frontend clients can reuse the same rendering contract for both structured JSON and free-text submissions.

## How to confirm Firestore is really being used

There are three easy checks.

1. The run listing:

```bash
curl "http://127.0.0.1:8080/api/v1/decision/runs"
```

Look for:

- `"persistence_backend": "firestore"`

2. The stored run:

```bash
curl "http://127.0.0.1:8080/api/v1/decision/run/RUN_ID"
```

You should see:

- the stored input payload
- the stored output payload
- the trace events

3. Firestore console:

- open Firestore in Google Cloud Console
- inspect `decision_twin_candidate_catalog`
- inspect `decision_twin_decision_runs`

Yes, new requests should appear there as they are created.

## Example payloads

Inline-candidate request:

- [decision_twin/examples/decision_run_request.json](decision_twin/examples/decision_run_request.json)

Catalog-backed request:

- [decision_twin/examples/decision_run_request_catalog.json](decision_twin/examples/decision_run_request_catalog.json)

Natural-language request:

- [decision_twin/examples/decision_run_natural_language_request.json](decision_twin/examples/decision_run_natural_language_request.json)

Example outputs:

- Response: [decision_twin/examples/decision_run_response.json](decision_twin/examples/decision_run_response.json)
- Briefing: [decision_twin/examples/decision_run_briefing.json](decision_twin/examples/decision_run_briefing.json)
- Trace: [decision_twin/examples/decision_run_trace.json](decision_twin/examples/decision_run_trace.json)

These example JSON files are intentionally committed so you can edit them, branch them, and hand them directly to a frontend builder without needing live credentials first.

## Benchmark fixtures

The repo includes a larger benchmark set:

- 540-profile catalog: [decision_twin/examples/benchmark/candidate_catalog_540.json](decision_twin/examples/benchmark/candidate_catalog_540.json)
- Six scenario definitions: [decision_twin/examples/benchmark/scenario_suite.json](decision_twin/examples/benchmark/scenario_suite.json)
- Six runnable request packs: [decision_twin/examples/benchmark/requests](decision_twin/examples/benchmark/requests)
- Manifest: [decision_twin/examples/benchmark/benchmark_manifest.json](decision_twin/examples/benchmark/benchmark_manifest.json)
- Generator: [decision_twin/scripts/generate_benchmark_fixtures.py](decision_twin/scripts/generate_benchmark_fixtures.py)
- Batch runner: [decision_twin/scripts/run_benchmark_matrix.py](decision_twin/scripts/run_benchmark_matrix.py)

The benchmark request packs now use `candidate_ids`, so the backend resolves the real candidate data from the catalog instead of duplicating the full profile objects in every request.

## Cloud Run deployment

### 1. Authenticate and select the project

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR_PROJECT_ID
```

### 2. Enable required services

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com firestore.googleapis.com
```

### 3. Create Artifact Registry

```bash
gcloud artifacts repositories create decision-twin \
  --repository-format=docker \
  --location=europe-west1
```

### 4. Prepare deployment env vars

Copy the template:

```bash
cp deploy/cloudrun.env.example.yaml deploy/cloudrun.env.yaml
```

PowerShell:

```powershell
Copy-Item deploy\cloudrun.env.example.yaml deploy\cloudrun.env.yaml
```

Set real values in `deploy/cloudrun.env.yaml` for:

- `OPENROUTER_API_KEY`
- `PERSISTENCE_BACKEND=firestore`
- `GOOGLE_CLOUD_PROJECT`
- `FIRESTORE_DATABASE_ID`
- `FIRESTORE_COLLECTION_PREFIX`
- `CORS_ALLOW_ORIGINS`

### 5. Build the container

```bash
gcloud builds submit \
  --config cloudbuild.yaml \
  --substitutions _IMAGE_URI=europe-west1-docker.pkg.dev/YOUR_PROJECT_ID/decision-twin/decision-twin-backend:latest
```

### 6. Deploy to Cloud Run

```bash
gcloud run deploy decision-twin-backend \
  --image europe-west1-docker.pkg.dev/YOUR_PROJECT_ID/decision-twin/decision-twin-backend:latest \
  --platform managed \
  --region europe-west1 \
  --allow-unauthenticated \
  --env-vars-file deploy/cloudrun.env.yaml \
  --min-instances 0 \
  --max-instances 1
```

### 7. Allow Firestore access

Cloud Run needs a service account with Firestore permissions.

The simplest role for this app is:

- `roles/datastore.user`

Example:

```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
  --role="roles/datastore.user"
```

### 8. Seed the catalog in the deployed project

After deployment, seed the 540 candidates into the same Firestore project:

```bash
python decision_twin/scripts/seed_firestore_candidate_catalog.py --project YOUR_PROJECT_ID
```

### 9. Smoke test the live service

```bash
curl https://YOUR_CLOUD_RUN_URL/health
curl https://YOUR_CLOUD_RUN_URL/api/v1/candidates?limit=3
curl https://YOUR_CLOUD_RUN_URL/api/v1/decision/runs
```

## GitHub-safe publishing

This repo is set up so you can push it to GitHub safely if you follow the normal rules.

Already protected:

- `.env` is ignored
- `deploy/cloudrun.env.yaml` is ignored
- `.adk/` is ignored
- local temp traces are ignored

What you should commit:

- `.env.example`
- `deploy/cloudrun.env.example.yaml`
- code
- tests
- example JSON payloads

What you should never commit:

- real `.env`
- real `deploy/cloudrun.env.yaml`
- service-account JSON keys
- real OpenRouter keys

How another user can set this up in their own project:

1. clone the repo
2. create their own GCP project
3. enable Firestore, Cloud Build, Artifact Registry, and Cloud Run
4. set their own `OPENROUTER_API_KEY`
5. copy `.env.example` to `.env`
6. seed their own Firestore candidate catalog
7. deploy with their own `deploy/cloudrun.env.yaml`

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
