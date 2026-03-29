# Setup, Testing, and Deployment

This guide contains the operational steps for running, testing, and deploying Decision Twin in your own environment.

## Start Here From Scratch

If you are setting this project up from zero in your own Google Cloud project, this is the shortest safe path:

1. Clone the repo.
2. Create and activate a virtual environment.
3. Copy [`.env.example`](../.env.example) to `.env`.
4. Put your own `OPENROUTER_API_KEY` and `GOOGLE_CLOUD_PROJECT` into `.env`.
5. Install dependencies with `pip install -r requirements.txt` and `pip install -r requirements-dev.txt`.
6. Authenticate with Google Cloud: `gcloud auth login` and `gcloud auth application-default login`.
7. Select your project with `gcloud config set project YOUR_PROJECT_ID`.
8. Enable Firestore, Cloud Run, Cloud Build, and Artifact Registry.
9. Create the Firestore database.
10. Seed the candidate catalog with [seed_firestore_candidate_catalog.py](../decision_twin/scripts/seed_firestore_candidate_catalog.py).
11. Run the API locally and test it with the natural-language example files in [decision_twin/examples](../decision_twin/examples).
12. Copy [deploy/cloudrun.env.example.yaml](../deploy/cloudrun.env.example.yaml) to `deploy/cloudrun.env.yaml`, fill in your own values, then deploy to Cloud Run.

The sections below are ordered so you can go from clone to live deployment without adding any extra services beyond OpenRouter and GCP.

## Files You Are Expected To Edit

These are the normal files each new user should copy or edit:

- [`.env.example`](../.env.example)
  Copy to `.env` for local runs.
- [deploy/cloudrun.env.example.yaml](../deploy/cloudrun.env.example.yaml)
  Copy to `deploy/cloudrun.env.yaml` for Cloud Run deployment.
- [decision_twin/examples/chat_prompt.txt](../decision_twin/examples/chat_prompt.txt)
  Quick natural-language prompt for a first local run.
- [decision_twin/examples/natural_language](../decision_twin/examples/natural_language)
  Additional natural-language scenarios and a sample JD.
- [decision_twin/examples/benchmark/candidate_catalog_540.json](../decision_twin/examples/benchmark/candidate_catalog_540.json)
  The catalog fixture you can edit and reseed into Firestore.
- [decision_twin/examples/open_role_payload.json](../decision_twin/examples/open_role_payload.json)
  Example requisition payload for the open-roles API.

These example files stay in the repo so they can be edited, reused, and versioned safely. They do not contain live secrets.

## Environment Variables

Copy the root [`.env.example`](../.env.example) to `.env` for local work.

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

## Local Development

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

1. Edit [decision_twin/examples/chat_prompt.txt](../decision_twin/examples/chat_prompt.txt) or one of the files in [decision_twin/examples/natural_language](../decision_twin/examples/natural_language).
2. Start the API with Uvicorn.
3. Hit `GET /health`.
4. Hit `GET /api/v1/candidates?limit=5`.
5. Hit `GET /api/v1/open-roles` to confirm the requisition API is exposed.
6. Use Swagger at `/docs` or a terminal request to post the natural-language prompt to `POST /api/v1/decision/run-natural-language`.
7. If you want a preview-only pass first, call `POST /api/v1/decision/preview-natural-language`.
8. Fetch the stored run back through `GET /api/v1/decision/run/{run_id}`.

## ADK Web Local Visualization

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
We need an SVP Battery JV Integration for Europe. The business context is a politically sensitive battery joint-venture integration with a 9-month window, major partner-governance risk, and pressure to accelerate launch readiness without breaking operational continuity. Our current leadership team is strong in plant operations but weak in external-partner governance and cross-border integration. Start with Nora Weiss, an internal governance-heavy integration leader; Adrian Vale, an external battery JV operator with launch and ramp-up experience; and Sofia Marin, an internal transformation leader with stronger speed credentials but weaker partner-management depth. Keep shortlist size to three, prefer continuity if fit is close, and recommend whether we should stay internal-first or run a blended search.
```

Treat this as a starter prompt, not a strict template. You can add extra role/JD detail, team context, constraints, or scenario notes in plain language, and the files in [decision_twin/examples/natural_language](../decision_twin/examples/natural_language) are there to show the kinds of extra context you can mix in.

## GCP Project Setup From Scratch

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

After that, the remaining steps in this guide are just env setup, catalog seeding, testing, and deployment.

## Firestore Setup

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

If you want different benchmark candidates, edit [decision_twin/examples/benchmark/candidate_catalog_540.json](../decision_twin/examples/benchmark/candidate_catalog_540.json) first, then run the seed command below.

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

### 5. Preview a natural-language request

Use one of the prompt files:

- [decision_twin/examples/chat_prompt.txt](../decision_twin/examples/chat_prompt.txt)
- [decision_twin/examples/natural_language/01_battery_jv_integration.txt](../decision_twin/examples/natural_language/01_battery_jv_integration.txt)
- [decision_twin/examples/natural_language/02_quality_recovery.txt](../decision_twin/examples/natural_language/02_quality_recovery.txt)
- [decision_twin/examples/natural_language/03_supplier_disruption.txt](../decision_twin/examples/natural_language/03_supplier_disruption.txt)

Fastest way to test:

1. open `http://127.0.0.1:8080/docs`
2. expand `POST /api/v1/decision/preview-natural-language`
3. paste the prompt text into the `message` field
4. set `run_if_ready` to `false` or leave it out
5. execute

What this endpoint does:

1. takes a free-text prompt
2. runs the ADK intake workflow
3. returns a structured `DecisionRunRequest` preview
4. tells you what is still missing if the prompt is not runnable yet

### 6. Run a full decision from natural language

Use the same prompt files and call:

- `POST /api/v1/decision/run-natural-language`

Fastest way to test:

1. open `http://127.0.0.1:8080/docs`
2. expand `POST /api/v1/decision/run-natural-language`
3. paste the prompt text into the `message` field
4. keep `run_if_ready` as `true`
5. execute

This endpoint returns the same final `DecisionRunResponse` shape that the frontend uses, so UI clients can stay NL-first while still receiving a structured decision payload.

## How To Confirm Firestore Is Really Being Used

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
- inspect `decision_twin_open_roles`
- inspect `decision_twin_decision_runs`

New requests should appear there as they are created.

## Natural-Language Example Files

The repo keeps a small NL-first example set:

- quick prompt: [decision_twin/examples/chat_prompt.txt](../decision_twin/examples/chat_prompt.txt)
- battery JV scenario: [decision_twin/examples/natural_language/01_battery_jv_integration.txt](../decision_twin/examples/natural_language/01_battery_jv_integration.txt)
- quality recovery scenario: [decision_twin/examples/natural_language/02_quality_recovery.txt](../decision_twin/examples/natural_language/02_quality_recovery.txt)
- supplier disruption scenario: [decision_twin/examples/natural_language/03_supplier_disruption.txt](../decision_twin/examples/natural_language/03_supplier_disruption.txt)
- sample role/JD: [decision_twin/examples/natural_language/role_jd_battery_jv.txt](../decision_twin/examples/natural_language/role_jd_battery_jv.txt)
- open-role payload: [decision_twin/examples/open_role_payload.json](../decision_twin/examples/open_role_payload.json)

These text files are meant to be copied, edited, and pasted into ADK Web, Swagger, or the frontend chat interface.

## Candidate Catalog Fixture

The repo keeps the Firestore seed dataset here:

- [decision_twin/examples/benchmark/candidate_catalog_540.json](../decision_twin/examples/benchmark/candidate_catalog_540.json)

This file is still useful even in an NL-first workflow because the backend hydrates candidate records from Firestore at run time.

## Open Roles API

The backend also exposes a Firestore-backed requisition store for frontend role management.

Endpoints:

- `GET /api/v1/open-roles`
- `GET /api/v1/open-roles/{requisition_id}`
- `POST /api/v1/open-roles`
- `PUT /api/v1/open-roles/{requisition_id}`
- `DELETE /api/v1/open-roles/{requisition_id}`

Use [decision_twin/examples/open_role_payload.json](../decision_twin/examples/open_role_payload.json) as the starter payload for Swagger or terminal requests.

## Cloud Run Deployment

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

## GitHub-Safe Publishing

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
- natural-language example prompts
- candidate catalog fixture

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
