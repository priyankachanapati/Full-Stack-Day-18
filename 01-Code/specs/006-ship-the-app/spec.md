# Spec 006 – Ship the app: CI/CD, Docker deployment and observability (Day 18 / FS10)

Status: implemented on branch `001-cicd-docker-observability` (PR #1, open; not merged). FR-1 to FR-14 verified by tests, CI and the Compose runs listed in `03-Evidence/evidence-index.md`; cloud deployment and merge blocking by branch protection are deviations (see the end of this file).
Source: curriculum rows A158–A163 (FS10). The lab asks for: 1) CI that lints, tests and builds the image;
2) a Compose deployment with a health endpoint; 3) secrets through the environment or a secret store; 4) a dashboard
or log query showing errors, latency and LLM cost per day. Rubric: CI completeness, reproducible deployment, secret
handling, observability, runbook.

## Stories
1. As a **developer**, every pull request and every push to `main` runs lint, tests, a Postgres migration check, the
   Playwright suite and the Docker build; one failing step makes the run fail.
2. As an **operator**, I start the whole application (database, API, web) from a clean clone with one documented
   command, and I can tell from the health endpoint whether the API can reach its database.
3. As an operator, no credential is in Git or in an image; I provide them in an untracked `.env` file.
4. As an operator, I can see API errors, request latency, LLM latency, and LLM tokens and estimated cost per day,
   and follow one request from the API through the LLM call in a trace.

## Functional requirements
| Id | Requirement |
|---|---|
| FR-1 | `.github/workflows/ci.yml`: triggers `pull_request` (to `main`), `push` (to `main`), `workflow_dispatch`. Jobs: backend (ruff, pytest with coverage, activities), Postgres (migrations up/down/up, Postgres smoke tests), frontend (oxlint, tsc, vitest, build), e2e (Playwright), docker (build both images, `docker compose up --wait`, health and login smoke test, `down -v`), secrets (pattern scan). The docker job needs the test jobs. uv, npm, Playwright browser, model and Docker layer caches. |
| FR-2 | Multi-stage `backend/Dockerfile` with uv: build stage installs the locked dependencies (`uv sync --locked --no-dev`) and downloads the embedding model; runtime stage has no uv, no compiler, runs as a non-root user, has a `HEALTHCHECK`. |
| FR-3 | `frontend/Dockerfile`: Node build stage, unprivileged nginx runtime stage; the browser calls `/api/...` on the same origin and nginx forwards to the API (no CORS needed, API not published). |
| FR-4 | `docker-compose.yml`: `db` (PostgreSQL 17, volume, `pg_isready` health check), `api` (migrations then uvicorn; starts only when `db` is healthy), `web` (starts only when `api` is healthy). Optional profile `observability`: Jaeger (traces), Prometheus (metrics), Grafana (dashboard). |
| FR-5 | PostgreSQL support through psycopg 3 (`postgresql+psycopg://`, sync and async). SQLite stays the default for development and the test suite. |
| FR-6 | `GET /health` (readiness): runs `SELECT 1` with a 2 s timeout. 200 `{"status":"ok","checks":{"database":"ok"}}` or 503 `{"status":"unavailable","checks":{"database":"unreachable"}}`. No error text, host name or URL in the body. `GET /health/live` (liveness): 200 `{"status":"ok"}` without touching dependencies. |
| FR-7 | Startup configuration check: the API refuses to start with a clear list of missing or invalid settings (`JWT_SECRET`, `DATABASE_URL`, numeric settings). Values are never printed. |
| FR-8 | Structured JSON logs (one object per line) with `request_id` and `trace_id`; one `http_request` line per request (method, route template, status, duration); unhandled errors logged with exception type and stack frames, without the exception message (it can contain SQL parameters). `X-Request-ID` is accepted when it is safe (1–64 characters `[A-Za-z0-9._-]`), otherwise generated, and returned on every response. |
| FR-9 | Prometheus metrics at `GET /metrics`: request count, error count (status ≥ 500 and 4xx separately by class) and latency histogram by route template; LLM request count, latency histogram, tokens (input/output) and estimated cost by operation and model. `/metrics` is not forwarded by the web container. |
| FR-10 | OpenTelemetry tracing: FastAPI server spans, SQLAlchemy spans, and one span per LLM call (`chat <model>`) with `gen_ai.*` attributes (system, request/response model, input/output tokens) plus `llm.latency_ms` and `llm.estimated_cost_usd`. Export over OTLP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; otherwise tracing is off. Span attributes never contain query strings, headers, prompts, ticket text or answers. |
| FR-11 | Table `llm_usage` (migration): one row per LLM operation (triage, chat, agent): time, operation, provider, model, status, input/output tokens, latency, estimated cost, request id, trace id. No text. |
| FR-12 | `GET /ops/llm-usage?days=7` (agents only): per day and model: requests, errors, tokens, estimated cost, average and maximum latency, plus the pricing used. |
| FR-13 | Pricing in `backend/src/ticket_api/observability/pricing.json` (USD per 1M tokens, source URL, date read). Unknown model → cost 0 and `priced: false`. |
| FR-14 | Grafana dashboard (provisioned from files): API errors, request rate, p95 latency by route, LLM p95 latency, LLM tokens per day, estimated LLM cost per day (from `llm_usage` in Postgres). Saved log queries in the runbook. |

## Secrets
- Only in an untracked `.env` (created by `deploy/init-env.sh` with random values) or the shell environment; Compose
  fails fast with `${VAR:?}` when a required one is missing. `.dockerignore` keeps `.env`, databases, caches out of
  the build context. CI needs no secret (tests use fakes; Compose smoke test generates throwaway values).
- `GROQ_API_KEY` is optional: without it the app runs with manual triage.

## Non-functional
- Existing behaviour and all existing tests stay; tests use no network and no real provider.
- Free only: GitHub Actions minutes, local Docker; no paid cloud resource without the learner's approval.
- Telemetry must not change API responses (other than the new headers and the health body) and must not break a
  request when the collector is down.

## Out of scope / deviations
- Cloud deployment (Azure Container Apps) needs the learner's Azure account; documented steps only unless approved.
- Merge blocking by branch protection depends on the GitHub plan for private repositories (checked on the real repo).
