# Day 18 – FS10 CI/CD, Deployment & Observability – assignment brief

Source: `References/curriculum-fullstack-days-09-20.md` (A158–A163) and the learner's Day 18 request (7 Dec 2026).
Day pass: lab rubric average ≥ 3.5 with no criterion below 3 (CI completeness, reproducible deployment, secret handling,
observability, runbook); knowledge check ≥ 80 %. Starting point: Full-Stack-Day-17 `41d0654` (branch
`001-debugging-performance-kb-search`, latest stable; Day 17 PR #1 still open and not merged; 501 backend, 101 frontend,
15 E2E, 24 + 5 activity tests green). Required tools (A162): GitHub Actions, Docker, OpenTelemetry or provider SDK, a
free hosting tier or local compose. Cursor/OpenCode are not named for this day.

| Id | Activity | Required output / check | Who |
|---|---|---|---|
| A158 | Kickoff | objectives, tool check | learner |
| A159 | CI/CD with GitHub Actions (video first 15 min; it is 20:39) | workflow runs lint and tests on every PR; check: lint, tests and build on PR; pass: failing test blocks merge | video: learner; lab: done |
| A160 | Containerized deployment (video 13:04:21–14:23:36) | multi-stage uv Dockerfile, docker-compose with Postgres (api + db + web), local run, then Azure Container Apps or similar; pass: compose up works from a clean clone | video: learner; lab: done locally; cloud: needs the learner's account and approval |
| A161 | Logging, monitoring, OpenTelemetry (video first 10 min; it is 20:51) | sketch spans and metrics; check: structured logs + one trace across API and LLM call; pass: trace shows LLM latency and token count | video + own sketch: learner; lab: done |
| A162 | Lab: Ship the App | 1) CI lint, test, build image 2) compose deployment + health endpoint 3) secrets via env/secret store 4) dashboard or log query: errors, latency, LLM cost per day; evidence: workflow file, Dockerfiles, compose file, observability screenshots; runbook | done; reviewer scores |
| A163 | Knowledge check (4 questions, ≥ 80 %) | LMS quiz | learner |

## Learner's extra requirements (7 Dec request)
Separate workspace and private repo `Full-Stack-Day-18`, feature branch, meaningful commits, PR not merged without
approval; PostgreSQL; health checks; clean-clone verification; no hard-coded secrets; free tier only; health endpoint with
healthy and unhealthy dependency tests; structured logs with request/trace ids, no PII/tokens/ticket text; metrics
(requests, errors, latency, LLM latency and tokens, daily usage and cost with documented pricing); OpenTelemetry trace
across API and LLM call; dashboard or log queries; deliberately failing test shown blocking CI, then restored; runbook;
all Day 17 tests kept; Google Doc in first person with figures, traceability table, deviations; demo if possible;
video viewing ranges and notes without claiming they were watched.

## Decisions (recorded)
- Local Docker Compose deployment; no cloud: the Azure CLI is not installed and no Azure account is available in this
  session; no paid resource created. Cloud steps documented in the runbook.
- PostgreSQL 17 in Compose (psycopg 3, sync + async); SQLite stays for development and the fast test suite; a separate
  CI job runs the migrations and API tests on PostgreSQL.
- Observability stack: OpenTelemetry SDK → Jaeger (traces), prometheus-client → Prometheus (metrics), Grafana
  (dashboard, provisioned from files), JSON logs to stdout with jq queries. All local, free, optional profile.
- LLM cost: one `llm_usage` row per model call; prices from the Groq models page (read 2026-12-07) in `pricing.json`;
  the account is on the free tier, so the figures are estimates of paid-tier cost.
- Branch protection: not available for private repositories on the GitHub Free plan (checked: HTTP 403). The failing
  check is shown on the PR; enforcing it needs a public repo or GitHub Pro (learner's decision).
