# Day 18 – evidence index

"live" = produced by running the command or app at that time; "saved" = a stored result shown again. All on 2026-12-07.
PNG files next to a `.txt` log are that log rendered as an image (`02-Documentation/scripts/render-terminal.mjs`), text unchanged.

| File | What it shows | Kind |
|---|---|---|
| `00-baseline/00-baseline-offline-tests.txt` | Day 17 copy before any change: backend 501, activities 24 + 5, frontend 101 | live |
| `10-tests/01-full-regression.txt`, `.png` | final local run: backend (coverage), activities, frontend, lint, typecheck | live |
| `10-tests/02-postgres-tests-local.txt` | migrations up/down/up, health, daily report, read-only role on PostgreSQL 17: 5 passed | live |
| `20-e2e/summary.txt`, `run-1/html-report/results.json` | Playwright 15/15 | live |
| `20-ci/01-branch-protection-not-available.txt` | GitHub Free private repo: branch protection and rulesets API answer 403 | live |
| `20-ci/02-run1-setup-failure.txt` | run 1 failed at job setup (`setup-uv@v10` tag missing, gitleaks permissions) | live |
| `20-ci/03-run2-green.txt`, `.png` | run 2: all 6 jobs green, test counts from the CI log | live |
| `20-ci/04-run3-gitleaks-blocked-false-positive.txt` | run 3 blocked by the secret scan; reviewed false positive | live |
| `20-ci/05-run4-lint-gate-blocked.txt` | first failing-test attempt stopped earlier by the lint gate (ruff E501 on my demo comment) | live |
| `20-ci/05-run5-failing-test-blocks.txt`, `05-run5-*.png` | deliberately failing test: 1 failed / 537 passed, backend job red, Docker job skipped, PR check failing | live (gh output rendered as PNG) |
| `20-ci/06-run6-restored-green.txt`, `.png` | run 6: test restored by `git revert` (file identical to before), all 6 jobs green, CI test counts | live (gh output rendered as PNG) |
| `30-docker/01-compose-refuses-without-secrets.txt` | `${VAR:?}` stops Compose without `.env` | live |
| `30-docker/02-compose-build.txt` | image build log | live |
| `30-docker/03-app-running-in-compose.png` | app served by the web container | live |
| `30-docker/04-clean-clone-compose-up.txt`, `.png` | fresh clone, `init-env.sh`, `build --no-cache`, `up --wait`, smoke test, `down -v` | live |
| `30-docker/04a-first-attempt-tmp-folder-not-shared.txt` | first clean-clone attempt failed: Docker Desktop does not share `/private/tmp` | live |
| `30-docker/05-image-size-and-contents.txt` | build vs runtime stage sizes, no uv/gcc/tests/.env in the image, non-root users | live |
| `40-health/01-compose-healthy.txt` | all containers healthy, `/health` 200 | live |
| `40-health/02-database-down-and-recovery.txt`, `.png` | db stopped: `/health` 503 in ~2 s, liveness 200, container unhealthy; recovery | live |
| `50-observability/01-traffic-run.txt` | traffic generator with real Groq calls | live |
| `50-observability/02-privacy-scan.txt` | traces, logs and metrics searched for secrets, ticket text, e-mails: none | live |
| `50-observability/03-traffic-and-5xx-episode.txt` | 500s during a database outage, log line with request and trace id | live |
| `50-observability/04-grafana-dashboard.png` | provisioned Grafana dashboard (errors, latency, LLM latency, tokens, daily cost) | live |
| `50-observability/05-jaeger-trace-api-to-llm-span.png` | trace API → DB → LLM span with tokens, latency, cost | live |
| `50-observability/06-json-logs-and-queries.txt`, `.png` | JSON log lines and jq queries: errors, p95 by route, tokens and cost per day | live |
| `50-observability/07-metrics-excerpt.txt` | Prometheus metrics; `/api/metrics` blocked at the proxy (404) | live |
| `50-observability/08-ops-llm-usage-report.txt` | `/ops/llm-usage`: daily tokens, latency, estimated cost, pricing source | live |
| `60-secrets/01-secret-scan.txt` | tracked files and history: no key patterns, no `.env` value found | live |
| `60-secrets/02-dashboard-role-least-privilege.txt` | Grafana DB role reads `llm_usage` only | live |
| `70-demo/Day-18-FS10-demo.webm` + 3 frames | 67 s recording: AI triage in the Compose app, health, Grafana, Jaeger LLM span | live |
