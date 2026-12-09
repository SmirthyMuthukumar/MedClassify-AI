# MedClassify AI — Phase 2 backend (FastAPI + PostgreSQL)

The Phase-1 assessment engine (`medclassify/`, unchanged) served as a REST API, with every
assessment, re-assessment, human review and audit event stored in PostgreSQL.

```
backend/
  app/
    main.py          app factory, CORS, startup (loads engine + DB once)
    config.py        settings from environment variables
    db.py            SQLAlchemy models: assessments, reviews, audit_events (JSONB on PostgreSQL)
    schemas.py       request/response models - the request model is generated from the rule engine's facts
    formspec.py      form sections/questions with show_if conditions for the frontend
    service.py       engine wrapper, persistence, review validation, stats
    routers/         assessments.py (write + workflow), reference.py (read-only reference data)
  medclassify/       Phase-1 engine (rules, retrieval, ML, conflicts, reports)
  data/              pre-built corpus artefacts (catalogue, chunks, registry, conflicts ...)
  tests/             19 API tests (SQLite by default, PostgreSQL via TEST_DATABASE_URL)
  schema.sql         PostgreSQL DDL (the API also creates tables on startup)
  openapi.json       exported OpenAPI 3.1 spec (24 endpoints)
  Dockerfile, docker-compose.yml, .env.example, requirements*.txt
```

## Run

**Docker (API + PostgreSQL):**
```bash
cp .env.example .env          # set API_KEY and CORS_ORIGINS
docker compose up --build
# Swagger UI: http://localhost:8000/docs
```

**Without Docker:**
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/medclassify   # omit for a local SQLite file
export API_KEY=dev-key
uvicorn app.main:app --reload --port 8000
```

**Tests:**
```bash
pip install -r requirements-dev.txt
pytest -q                                                    # SQLite
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost/medclassify_test pytest -q   # PostgreSQL (drops tables!)
```

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | SQLite file | `postgresql+psycopg://user:pass@host:5432/db` in production |
| `API_KEY` | unset (no auth) | if set, every `/api/*` call except `/api/health` needs header `X-API-Key` |
| `CORS_ORIGINS` | localhost + `*.lovable.app` | browser origins allowed; `*` matches one sub-domain label |
| `DECISION_POLICY` | `strict` | `assisted` lets text-inferred rules + confident ML propose a low-confidence class |
| `USE_DENSE_RETRIEVAL` | auto | `false` = TF-IDF only; needs `sentence-transformers` when on |
| `ANTHROPIC_API_KEY`, `LLM_MODEL` | unset | optional LLM-drafted narrative (`?narrative_llm=true`); needs `anthropic` |
| `MEDCLASSIFY_DATA_DIR` | `./data` | location of the corpus artefacts |

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | liveness (no auth) |
| GET | `/api/meta` | engine version, corpus summary, policy, ML training stats, capabilities |
| GET | `/api/form-spec` | form sections + questions + `show_if` conditions for the UI |
| GET | `/api/schema/assessment-request` | JSON schema of the request |
| POST | `/api/assessments/preview` | run an assessment without saving (live preview) |
| POST | `/api/assessments` | assess and save → full report |
| GET | `/api/assessments` | list (`q`, `decision_status`, `review_status`, `latest_only`, `limit`, `offset`) |
| GET | `/api/assessments/{id}` | full record incl. report and reviews |
| GET | `/api/assessments/{id}/report.md` | report as Markdown |
| GET | `/api/assessments/{id}/questions` | open questions, unresolved rules, inferred facts |
| POST | `/api/assessments/{id}/reassess` | `{"updates": {...}}` → new revision linked to the parent |
| GET | `/api/assessments/{id}/history` | all revisions |
| POST | `/api/assessments/{id}/reviews` | reviewer decision (`ACCEPTED`/`MODIFIED`/`REJECTED`/`NEEDS_INFO`) |
| GET | `/api/assessments/{id}/audit` | audit trail |
| GET | `/api/stats` | counts by status, reviewer agreement rate |
| GET | `/api/rules`, `/api/rules/{rule_id}` | encoded rules; one rule with provision text in both MDR versions |
| GET | `/api/catalogue/search`, `/api/catalogue/{entry_id}` | official list search; entry + same-name entries |
| GET | `/api/evidence/search` | cited passages from the corpus |
| GET | `/api/conflicts` | devices with more than one class |
| GET | `/api/documents`, `/api/amendments`, `/api/first-schedule/diff`, `/api/coverage` | version-awareness data |

### Review rules enforced by the API
* `ACCEPTED` only when the engine proposed a class, and it keeps that class.
* `MODIFIED` requires `final_class` and a justification (≥ 10 characters).
* `REJECTED` requires a reason; `REJECTED`/`NEEDS_INFO` cannot set a class.
* Every review updates the stored report's `review` block and writes an audit event.

## Verified here
* 19/19 tests pass on SQLite and on PostgreSQL 16; `schema.sql` loads cleanly into an empty PostgreSQL database.
* Live `uvicorn` run against PostgreSQL: health, API-key rejection, assessment creation and `/docs` checked with curl.
* Tested with FastAPI 0.162, Starlette 1.7, Pydantic 2.13, SQLAlchemy 2.1, psycopg 3. The Docker image itself was
  not built in this environment.

## Security note
`X-API-Key` is a shared secret. A browser app exposes it to anyone who opens the page, so it only keeps
casual traffic out. Before real users, put user login in front (for example Supabase Auth in the Lovable app)
and verify the user's JWT in `app/deps.py` instead of the static key.

Decision support only — every proposal requires review by a qualified regulatory professional.
