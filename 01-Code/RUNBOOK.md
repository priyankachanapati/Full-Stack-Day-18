# Runbook – ticket application (Docker Compose)

All commands run in `01-Code/`. Needs Docker with Compose v2 and `python3` (only for `deploy/init-env.sh` and
`deploy/traffic.py`). Every host port is bound to 127.0.0.1.

| Service | What | URL on this machine | Health |
|---|---|---|---|
| `web` | nginx: React build + `/api` proxy | http://127.0.0.1:8090 | `/healthz` |
| `api` | FastAPI (uvicorn, 1 process) | http://127.0.0.1:8070 (debugging only) | `/health` (DB), `/health/live` |
| `db` | PostgreSQL 17, volume `db-data` | not published | `pg_isready` |
| `jaeger` | traces (profile `observability`) | http://127.0.0.1:16686 | – |
| `prometheus` | metrics (profile `observability`) | http://127.0.0.1:9090 | – |
| `grafana` | dashboard (profile `observability`) | http://127.0.0.1:3300 (user `admin`) | – |

Ports can be changed in `.env` (`WEB_PORT`, `API_PORT`, `GRAFANA_PORT`, `JAEGER_PORT`, `PROMETHEUS_PORT`).

## 1. First start (clean clone)

```sh
git clone https://github.com/priyankachanapati/Full-Stack-Day-18.git && cd Full-Stack-Day-18/01-Code
./deploy/init-env.sh                                           # .env with random secrets (mode 600, git-ignored)
# optional: paste GROQ_API_KEY=... into .env for real AI triage/chat/agent
docker compose --profile observability up -d --build --wait    # or without --profile: db + api + web only
set -a; . ./.env; set +a
docker compose exec -T -e SEED_PASSWORD="$SEED_PASSWORD" api python -m ticket_api.seed   # demo users, once
```

Open http://127.0.0.1:8090 and sign in as `chen@example.com` (agent) or `asha@example.com` (employee) with
`SEED_PASSWORD` from `.env`. Grafana: `admin` / `GRAFANA_ADMIN_PASSWORD` from `.env`, dashboard
"Ticket app – API, LLM latency and daily LLM cost". `--wait` returns only when every health check passes;
the API starts after the database is healthy and the web container after the API is healthy.

Start-up order inside the API container (`backend/docker/entrypoint.sh`): configuration check (names of missing
settings, never values) → `alembic upgrade head` → uvicorn.

## 2. Stop, start, restart, update

| Task | Command |
|---|---|
| Status and health | `docker compose --profile observability ps` |
| Stop (keep data) | `docker compose --profile observability stop` |
| Start again | `docker compose --profile observability up -d --wait` |
| Restart one service | `docker compose restart api` (then `docker compose ps` until `healthy`) |
| Deploy new code | `git pull && docker compose --profile observability up -d --build --wait` (migrations run on start) |
| Change a setting / secret | edit `.env`, then `docker compose up -d --wait` (re-creates the changed services) |
| Remove containers (keep data) | `docker compose --profile observability down` |
| Remove everything incl. data | `docker compose --profile observability down -v` (**deletes the database volume**) |

Restart policy is `unless-stopped`: containers come back after a crash or a Docker restart.

## 3. Where the logs are

All logs go to stdout and are kept by Docker (`docker compose logs`). API and web logs are one JSON object per line.
The API log also has a few plain-text start-up lines (alembic, uvicorn), so the queries use `jq -R 'fromjson? | ...'`, which skips them.

```sh
docker compose logs -f api web                         # follow
docker compose logs --since 30m api                    # last 30 minutes
docker compose logs --no-log-prefix api | jq -cR 'fromjson? | select(.level=="ERROR")'               # errors
docker compose logs --no-log-prefix api | jq -cR 'fromjson? | select(.event=="http_request" and .status>=500) | {ts,route,status,request_id,trace_id}'
docker compose logs --no-log-prefix api | jq -cR 'fromjson? | select(.event=="http_request") | {route,duration_ms}' | sort | tail   # slow requests: see dashboard p95
docker compose logs --no-log-prefix api | jq -cR 'fromjson? | select(.event=="llm_call") | {ts,operation,model,status,input_tokens,output_tokens,latency_ms,estimated_cost_usd}'
docker compose logs --no-log-prefix api | jq -sR '[split("\n")[] | fromjson? | select(.event=="llm_call")] | group_by(.ts[0:10]) | map({day:.[0].ts[0:10], calls:length, tokens:(map(.input_tokens+.output_tokens)|add), usd:(map(.estimated_cost_usd)|add)})'
docker compose logs --no-log-prefix api | jq -cR 'fromjson? | select(.request_id=="<id from the X-Request-ID header>")'   # one request
docker compose logs --no-log-prefix web | jq -cR 'fromjson? | select(.status>=500)'                                    # nginx view
```

Fields: `ts` (UTC), `level`, `logger`, `event` (`http_request`, `llm_call`, `ai_triage`, `ai_chat`,
`health_check_failed`, `agent_tool_call`, …), `request_id` (also in the `X-Request-ID` response header and the
nginx log), `trace_id` (open it in Jaeger: http://127.0.0.1:16686/trace/<trace_id>), `error_type` and `stack`
(file:line frames only) for exceptions. Never logged: passwords, tokens, API keys, prompts, answers, ticket text,
query strings.

Daily LLM usage and estimated cost without Grafana (agent token needed):
`curl -H "Authorization: Bearer <token>" "http://127.0.0.1:8090/api/ops/llm-usage?days=7"`.
Pricing assumptions: `backend/src/ticket_api/observability/pricing.json` (Groq list prices read 2026-12-07; the free tier
is billed 0, so the figures are "what this would cost on the paid tier").

## 4. Troubleshooting

| Symptom | Check | Fix |
|---|---|---|
| `required variable … is missing a value: run ./deploy/init-env.sh` | `.env` missing | `./deploy/init-env.sh` (never overwrites an existing file) |
| `api` exits at once, log `Invalid configuration: JWT_SECRET …` | `docker compose logs api` (lists names only) | correct the named setting in `.env`, `docker compose up -d --wait` |
| `api` is `unhealthy`, `/health` → 503 `{"database":"unreachable"}` | `docker compose ps db`, `docker compose logs db` | `docker compose start db`; the API recovers on its own (tested: 503 → 200 about 5 s after the DB is back, no restart) |
| `/health/live` 200 but `/health` 503 | the process is fine, the DB is not | as above; do not restart the API, it would not help |
| Web shows "Cannot reach the server" / 502 | `curl -s 127.0.0.1:8090/api/health`; `docker compose ps api` | wait for `api` healthy; nginx re-resolves the API address every 10 s (a re-created API container gets a new IP) |
| Password authentication failed for user `tickets` after changing `POSTGRES_PASSWORD` | the password is set only when the volume is first created | put the old value back, or `down -v` (deletes data) |
| Grafana LLM panels empty / "permission denied" | `docker compose logs db \| grep -i "reader role"`; the role is created only when the volume is new | `docker compose exec db psql -U tickets -d tickets`, then `CREATE ROLE grafana_reader LOGIN PASSWORD '<GRAFANA_DB_PASSWORD from .env>';` and `GRANT SELECT ON llm_usage TO grafana_reader;` |
| No traces in Jaeger | `OTEL_EXPORTER_OTLP_ENDPOINT` in `.env`; profile running | set `http://jaeger:4318`, `docker compose --profile observability up -d --wait` |
| AI triage says "unavailable, triage manually" | `docker compose logs --no-log-prefix api \| jq -cR 'fromjson? \| select(.event=="llm_call")'` → `status` (`error:auth`, `error:rate_limited`, `error:timeout`) | key in `.env`; Groq free-tier limits; manual triage keeps working |
| Port already in use | `lsof -nP -iTCP:<port> -sTCP:LISTEN` | change `WEB_PORT`/`API_PORT`/… in `.env` |
| Disk full | `docker system df` | `docker image prune`; old Prometheus data is kept 15 days |

Backup and restore of the database:
`docker compose exec -T db pg_dump -U tickets tickets > backup.sql` and
`docker compose exec -T db psql -U tickets -d tickets < backup.sql`.

## 5. CI

`.github/workflows/ci.yml` runs on every pull request to `main`, on pushes to `main`, and by hand
(`gh workflow run CI`). Jobs: backend, postgres, frontend, e2e, secrets, then docker (needs all others).
`gh run list`, `gh run view <id> --log-failed`. A red job blocks a green PR check. Enforcing "no merge while red"
needs branch protection, which GitHub offers for private repositories only on a paid plan (see the Day 18 document).

## 6. Cloud (not deployed)

The images are ready for a serverless container service. Azure Container Apps outline (needs the learner's Azure account
and approval; Postgres would be Azure Database for PostgreSQL Flexible Server, which is not free beyond the trial):
`az group create`, `az acr create --sku Basic` + `az acr build` for both images, `az containerapp env create`,
`az containerapp create` for `api` (secrets via `--secrets` / Key Vault references, `DATABASE_URL`, health probe `/health`)
and `web` (ingress external, custom domain with `az containerapp hostname add` + managed certificate).
