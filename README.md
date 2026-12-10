# Full-Stack-Day-18 – FS10 CI/CD, Deployment & Observability

Ticket application from Full-Stack-Day-17 (branch `001-debugging-performance-kb-search`, commit `41d0654`, copied
unchanged with `git archive`; manifest `02-Documentation/reused-code-day17-41d0654.sha256`, 272 files). Work on branch
`001-cicd-docker-observability`, PR #1. All Day 17 features and tests are kept.
Baseline tests of the copy: `03-Evidence/00-baseline/00-baseline-offline-tests.txt` (backend 501, activities 24 + 5, frontend 101).

| Part | Where |
|---|---|
| Spec | `01-Code/specs/006-ship-the-app/spec.md` |
| CI (GitHub Actions) | `.github/workflows/ci.yml` |
| Docker | `01-Code/backend/Dockerfile` (multi-stage, uv), `01-Code/frontend/Dockerfile` + `docker/nginx.conf`, `01-Code/compose.yaml` |
| Secrets | `01-Code/deploy/init-env.sh` → `01-Code/.env` (git-ignored), `01-Code/.env.example`, `backend/src/ticket_api/config.py` |
| Health | `backend/src/ticket_api/routers/system.py` (`/health` readiness with DB check, `/health/live`) |
| Observability | `backend/src/ticket_api/observability/` (logs, metrics, tracing, LLM usage, pricing), `routers/ops.py` (`/ops/llm-usage`) |
| Dashboard | `01-Code/deploy/grafana/` (provisioned), `01-Code/deploy/prometheus/prometheus.yml` |
| Runbook | `01-Code/RUNBOOK.md` |
| Tests | `backend/tests/test_observability.py`, `backend/tests/test_postgres.py` |
| Evidence | `03-Evidence/` (index: `evidence-index.md`) |

## Quick start (clean clone)

    cd 01-Code
    ./deploy/init-env.sh                                          # .env with random secrets
    docker compose --profile observability up -d --build --wait   # db, api, web + Jaeger, Prometheus, Grafana
    open http://127.0.0.1:8090                                    # app;  Grafana http://127.0.0.1:3300, Jaeger http://127.0.0.1:16686

Details, logs and troubleshooting: `01-Code/RUNBOOK.md`.

## Development checks

    01-Code/run-tests.sh                        # backend, activities, frontend (offline)
    cd 01-Code/frontend && npm run e2e          # Playwright
    TEST_POSTGRES_URL=postgresql://... uv run pytest tests/test_postgres.py   # in 01-Code/backend, empty throwaway DB
