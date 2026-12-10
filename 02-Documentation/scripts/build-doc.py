"""Builds the Day 18 Google Doc as one HTML file (figures as data URIs), for upload with Drive create_file.

Usage: python3 build-doc.py <out.html> <tree.txt>
<tree.txt> is the list of paths in the pushed branch (gh api .../git/trees/<branch>?recursive=1); every GitHub link
is checked against it and the build fails on an unknown path.
"""

import base64
import html
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "https://github.com/priyankachanapati/Full-Stack-Day-18"
BRANCH = "001-cicd-docker-observability"
PR = f"{REPO}/pull/1"
VIDEO = "https://drive.google.com/file/d/1MZdFdXkhJUI6R8PyxPHxRDBV9ubZVqV9/view"  # private Drive copy of the demo
RUNS = {
    1: ("47761717481", "f3b11f5", "failure – job set-up: `setup-uv@v10` tag does not exist; gitleaks lacked PR read access"),
    2: ("47762187846", "87efef4", "success – all 6 jobs green (8 min 40 s)"),
    3: ("47763491105", "2560fa2", "failure – secret scan blocked: reviewed false positive (public CPython GPG key id)"),
    4: ("47764164060", "981815c", "failure – lint gate (ruff E501 on my demo comment) stopped the job before pytest"),
    5: ("47764726253", "8889f55", "failure – deliberately failing test: 1 failed, 537 passed; Docker job skipped"),
    6: ("47765599731", "e49942d", "success – test restored by revert; all 6 jobs green"),
}

out_path, tree_path = sys.argv[1], sys.argv[2]
TREE = set(Path(tree_path).read_text().split())
figure_no = 0


def link(path, text=None):
    p = path.rstrip("/")
    if p not in TREE:
        raise SystemExit(f"unknown path in repo tree: {p}")
    kind = "tree" if path.endswith("/") else "blob"
    return f'<a href="{REPO}/{kind}/{BRANCH}/{p}">{html.escape(text or Path(p).name)}</a>'


def run_link(n):
    rid = RUNS[n][0]
    return f'<a href="{REPO}/actions/runs/{rid}">run {n}</a>'


def esc(s):
    return html.escape(s)


TD = 'style="border:0.75pt solid #999999;padding:4pt;vertical-align:top"'
TH = 'style="border:0.75pt solid #999999;padding:4pt;background-color:#dce6f2;font-weight:bold;vertical-align:top"'


def table(headers, rows, widths=None):
    cols = len(headers)
    widths = widths or [468 // cols] * cols
    h = "".join(f'<th {TH} width="{w}">{c}</th>' for c, w in zip(headers, widths))
    body = "".join("<tr>" + "".join(f"<td {TD}>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table style="border-collapse:collapse;width:468pt">{"<tr>" + h + "</tr>"}{body}</table><p></p>'


def code(text):
    lines = "<br>".join(esc(line).replace(" ", "&nbsp;") for line in text.strip("\n").split("\n"))
    return (
        f'<table style="border-collapse:collapse;width:468pt"><tr><td style="border:0.75pt solid #bbbbbb;'
        f'background-color:#f3f3f3;padding:5pt;font-family:Courier New;font-size:8.5pt">{lines}</td></tr></table><p></p>'
    )


def figure(rel, caption, kind):
    """Embeds an evidence image (JPEG, 1400 px wide) with an italic caption below it."""
    global figure_no
    figure_no += 1
    src = ROOT / rel
    with tempfile.TemporaryDirectory() as tmp:
        jpg = Path(tmp) / "f.jpg"
        subprocess.run(
            ["sips", "-s", "format", "jpeg", "-s", "formatOptions", "82", "--resampleWidth", "1400", str(src), "--out", str(jpg)],
            check=True,
            capture_output=True,
        )
        data = base64.b64encode(jpg.read_bytes()).decode()
        w, h = (int(x) for x in subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(jpg)], capture_output=True, text=True, check=True).stdout.split()[-3::2])
    width = 465
    height = round(h * width / w)
    return (
        f'<p><img src="data:image/jpeg;base64,{data}" width="{width}" height="{height}"></p>'
        f"<p><i>Figure {figure_no} – {caption} ({kind}). Evidence file: {link(rel)}</i></p>"
    )


def h1(t, brk=True):
    pb = ' style="page-break-before:always"' if brk else ""
    return f"<h1{pb}><b>{t}</b></h1>"


def h2(t):
    return f"<h2><b>{t}</b></h2>"


def p(t):
    return f"<p>{t}</p>"


def ul(items):
    return "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>"


parts = []
A = parts.append
A('<p class="title" style="font-size:24pt"><b>Day 18 – FS10 CI/CD, Deployment &amp; Observability</b></p>')
A(table(["Item", "Detail"], [
    ["Module", "FS10 – CI/CD, Deployment &amp; Observability (activities A158–A163)"],
    ["Deliverables", "Lab A162 “Ship the App”: CI pipeline, Docker Compose deployment with PostgreSQL and health checks, secrets handling, structured logs, metrics, OpenTelemetry traces, LLM usage and cost per day, dashboard, runbook"],
    ["Week / Day", "Full-stack track, Day 18 (7 December 2026)"],
    ["Status", "Completed – Pending Review (not submitted)"],
    ["Starting point", "Full-Stack-Day-17, branch <code>001-debugging-performance-kb-search</code>, commit <code>41d0654</code> (copied, Day 17 repository not changed)"],
    ["Repository", f'<a href="{REPO}">{REPO}</a> (private), branch <code>{BRANCH}</code>'],
    ["Pull request", f'<a href="{PR}">PR #1</a> – open, not merged (merge only with my approval)'],
    ["Final CI run", f'{run_link(6)} – all six jobs green on commit <code>{RUNS[6][1]}</code>'],
    ["Deployment", "Local Docker Compose (http://127.0.0.1:8090); no cloud deployment (see section 13)"],
    ["Demo recording", f'<a href="{VIDEO}">Drive video</a> (private; 67 s, no captions) and ' + link("03-Evidence/70-demo/Day-18-FS10-demo.webm", "Day-18-FS10-demo.webm") + " in the repository"],
], [110, 358]))

# 1 overview
A(h1("1. Overview and Learning Objectives"))
A(p("On Day 18 I took the ticket application from Day 17 (FastAPI, React, SQLite, Groq LLM triage and chat, knowledge-base search) and made it shippable: every pull request is now checked by GitHub Actions, the whole application runs with one <code>docker compose up</code> against PostgreSQL, a health endpoint reports the database state, and I can see what the application and its LLM calls are doing through JSON logs, Prometheus metrics, OpenTelemetry traces in Jaeger and a Grafana dashboard. I did not rebuild the application; I added these layers around it and kept all Day 17 tests."))
A(table(["Learning objective", "Where it is fulfilled"], [
    ["Build a CI pipeline that lints, tests and builds on every PR (A159)", "Section 3 – six jobs, caching, failing test blocks the run"],
    ["Containerise the app with a multi-stage uv Dockerfile and Compose with Postgres (A160)", "Section 4 – API, web and db images; clean-clone check"],
    ["Health endpoint with a dependency check", "Section 5 – 200/503, outage test"],
    ["Handle secrets through the environment", "Section 6 – <code>.env</code> generator, fail-fast Compose, config check, scans"],
    ["Structured logs, metrics and one trace across the API and the LLM call (A161)", "Sections 7 and 8"],
    ["Dashboard or log query for errors, latency and LLM cost per day (A162.4)", "Section 9"],
    ["Runbook for operating the deployment", "Section 11"],
], [250, 218]))

# 2 architecture
A(h1("2. Architecture and Approach"))
A(p(f"I created a separate workspace and the private repository <code>Full-Stack-Day-18</code>, copied the Day 17 code from commit <code>41d0654</code> with <code>git archive</code> and recorded a SHA-256 manifest of the 272 copied files ({link('02-Documentation/reused-code-day17-41d0654.sha256')}). Before changing anything I ran the Day 17 suites on the copy ({link('03-Evidence/00-baseline/00-baseline-offline-tests.txt')}: 501 backend, 24 + 5 activity and 101 frontend tests green). I wrote the specification first ({link('01-Code/specs/006-ship-the-app/spec.md')}, FR-1 to FR-14) and worked on the branch <code>{BRANCH}</code>."))
A(figure("02-Documentation/diagrams/architecture-day18.png", "CI pipeline, Compose services and the observability profile", "diagram drawn for this document"))
A(table(["Component", "Choice"], [
    ["CI", "GitHub Actions (checkout v7, setup-uv v10.4.2, setup-node v7, cache v6, buildx v4, build-push v7, gitleaks v3)"],
    ["Images", "python:3.12-slim-bookworm + uv 0.13.9 (multi-stage); node:24-alpine build → nginx-unprivileged 1.29"],
    ["Database", "PostgreSQL 17 (psycopg 3, sync + async); SQLite stays for development and the fast test suite"],
    ["Tracing", "OpenTelemetry SDK 1.46, FastAPI and SQLAlchemy instrumentation, OTLP/HTTP → Jaeger 2.13"],
    ["Metrics / dashboard", "prometheus-client 0.26 → Prometheus 3.8 → Grafana 12.3 (provisioned from files)"],
    ["Logs", "JSON lines on stdout (own formatter), queried with <code>docker compose logs</code> + jq"],
    ["LLM", "Groq <code>openai/gpt-oss-20b</code> (free tier); cost estimated from list prices"],
], [110, 358]))

# 3 CI
A(h1("3. Continuous Integration with GitHub Actions (A159, A162.1)"))
A(h2("3.1 Requirements and how they are met"))
A(table(["Lab requirement", "How it is met"], [
    ["Runs on every pull request and push", "<code>on: pull_request</code> and <code>push</code> to <code>main</code>, plus <code>workflow_dispatch</code>; concurrency cancels outdated runs of the same branch"],
    ["Backend lint and tests", "job <b>backend</b>: <code>ruff check</code>, <code>ruff format --check</code>, pytest with a 90 % coverage gate, LLM activity tests"],
    ["Frontend lint and tests", "job <b>frontend</b>: oxlint, <code>tsc</code>, vitest, production build; job <b>e2e</b>: 15 Playwright tests"],
    ["Database", "job <b>postgres</b>: PostgreSQL 17 service container, migrations up/down/up, API and report tests on Postgres"],
    ["Docker image build", "job <b>docker</b> (needs the other five): builds both images, checks non-root users, starts Compose, smoke test, DB outage test"],
    ["Failing test or build blocks", "any failed step fails its job and the workflow; the docker job is skipped (runs 4 and 5)"],
    ["Caching", "uv cache keyed on <code>uv.lock</code>, npm cache, Playwright browsers, embedding model, Docker layers (<code>type=gha</code>)"],
    ["No secrets in CI", "throwaway secrets generated in the job and never printed; gitleaks over the whole history"],
], [140, 328]))
A(p(f"The workflow file is {link('.github/workflows/ci.yml')}. The heart of the Docker job is the health-gated start and the outage test:"))
A(code("""      - name: docker compose up (db -> api -> web, health-gated)
        run: docker compose up -d --no-build --wait --wait-timeout 180
      - name: Health endpoint reports the database outage (503) and recovers
        run: |
          docker compose stop db
          code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8090/api/health)
          test "$code" = 503
          docker compose start db
          for i in $(seq 1 30); do curl -sf http://127.0.0.1:8090/api/health && exit 0; sleep 2; done; exit 1"""))
A(h2("3.2 Real runs on PR #1"))
A(p("All runs below happened on the pull request; I kept the failed ones because each one shows a gate doing its job."))
A(table(["Run", "Commit", "Result"], [[run_link(n), f"<code>{c}</code>", esc(t).replace("`", "")] for n, (_, c, t) in RUNS.items()], [60, 70, 338]))
A(figure("03-Evidence/20-ci/03-run2-green.png", "run 2: all six jobs green after I fixed the action version and the gitleaks permission", "live gh CLI output, rendered as an image"))
A(h2("3.3 A deliberately failing test blocks the workflow"))
A(p(f"To prove that a failing test stops the pipeline I changed one assertion in <code>test_health</code> so that it expected <code>\"healthy\"</code> instead of <code>\"ok\"</code> and pushed it. My first attempt ({run_link(4)}) was stopped even earlier by the lint gate, because my comment line was 103 characters long; I shortened it, and in {run_link(5)} lint and format passed and pytest failed on exactly that assertion (1 failed, 537 passed). The backend job turned red, the Docker job was skipped and the PR showed a failing check. I then restored the test with <code>git revert</code> (the file is byte-identical to before, 0 diff lines) and {run_link(6)} was green again."))
A(figure("03-Evidence/20-ci/05-run5-failing-test-log.png", "run 5, backend job log: lint passed, then pytest failed on the changed assertion", "live CI log, rendered as an image"))
A(figure("03-Evidence/20-ci/05-run5-pr-checks-failing.png", "PR #1 checks during run 5: 1 failing, Docker job skipped", "live gh CLI output, rendered as an image"))
A(figure("03-Evidence/20-ci/06-run6-restored-green.png", "run 6 after the revert: all jobs green", "live gh CLI output, rendered as an image"))
A(p(f"Merge blocking: GitHub answers 403 for branch protection and rulesets on a private repository on the Free plan ({link('03-Evidence/20-ci/01-branch-protection-not-available.txt')}). The red check is visible on the PR, but GitHub cannot enforce it. Enforcing it needs a public repository or GitHub Pro – that is my decision and I have not changed anything (see section 13). The CI screenshots are the real <code>gh</code> CLI output rendered as images, because the GitHub web pages of a private repository need my signed-in browser."))

# 4 Docker
A(h1("4. Containerised Deployment with Docker Compose (A160, A162.2)"))
A(h2("4.1 Images"))
A(p(f"The API image ({link('01-Code/backend/Dockerfile')}) has two stages. The build stage copies uv 0.13.9 and installs the locked dependencies without the project and without dev tools; it also downloads the local embedding model once so the container works offline. The runtime stage copies only the virtual environment, the extracted model, the migrations and the source, and runs as user <code>app</code> (uid 10001)."))
A(code("""RUN --mount=type=cache,target=/root/.cache/uv \\
    --mount=type=bind,source=uv.lock,target=uv.lock \\
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \\
    uv sync --locked --no-dev --no-install-project
...
FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --gid 10001 app && useradd --uid 10001 --gid app --create-home app
COPY --from=build --chown=app:app /app/.venv /app/.venv
USER app
HEALTHCHECK --interval=10s --timeout=4s --start-period=40s --retries=3 CMD python -c "...urlopen('http://127.0.0.1:8000/health')..\""""))
A(p(f"The entrypoint ({link('01-Code/backend/docker/entrypoint.sh')}) checks the configuration first, then runs <code>alembic upgrade head</code>, then starts uvicorn. The web image ({link('01-Code/frontend/Dockerfile')}) builds the React app with Node and serves it from an unprivileged nginx that also proxies <code>/api</code> to the API ({link('01-Code/frontend/docker/nginx.conf')}). I measured what the multi-stage builds save ({link('03-Evidence/30-docker/05-image-size-and-contents.txt')}):"))
A(table(["Image", "Build stage", "Runtime image", "Not in the runtime image"], [
    ["ticket-api", "1.21 GB", "1.15 GB", "uv, compiler, tests, caches, <code>.env</code>; the 83 MB model archive (I removed it after extraction: 1.32 → 1.15 GB)"],
    ["ticket-web", "442 MB", "82 MB", "Node, node_modules, sources"],
], [70, 70, 80, 248]))
A(p("Most of the API image is the Python environment itself (chromadb pulls in onnxruntime and the kubernetes client); that is a dependency choice from Day 17, not something the Dockerfile can remove."))
A(h2("4.2 Compose"))
A(p(f"{link('01-Code/compose.yaml')} starts <b>db</b> (postgres:17-alpine with a volume and <code>pg_isready</code> check), <b>api</b> (starts only when db is healthy) and <b>web</b> (starts only when api is healthy). All ports are bound to 127.0.0.1. The profile <code>observability</code> adds Jaeger, Prometheus and Grafana."))
A(figure("03-Evidence/30-docker/03-app-running-in-compose.png", "the application served by the web container from the Compose stack", "live"))
A(h2("4.3 Clean-clone check"))
A(p("I cloned the pushed branch into a new folder, created a fresh <code>.env</code>, built both images with <code>--no-cache</code> (105 s), started everything with <code>up --wait</code> (17 s, all healthy), seeded the demo users, called the health endpoint through the web container and ran the traffic script, then removed everything with <code>down -v</code>. My first attempt from a folder under <code>/private/tmp</code> failed because Docker Desktop does not share that folder with containers (bind mount of <code>prometheus.yml</code>); I kept that log too."))
A(figure("03-Evidence/30-docker/04-clean-clone-compose-up.png", "clean clone: no-cache build, compose up, seed, health 200, smoke traffic, down -v", "saved log of a live run, rendered as an image"))

# 5 health
A(h1("5. Health Endpoint"))
A(p(f"<code>GET /health</code> is a readiness check ({link('01-Code/backend/src/ticket_api/routers/system.py')}): it runs <code>SELECT 1</code> on the async engine with a 2 s timeout. <code>GET /health/live</code> only says the process answers. The body never contains error text, host names or URLs; the reason goes to the log as <code>error_type</code>."))
A(code("""@router.get("/health", response_model=Health, responses={503: {"model": Health}})
async def health(db: AsyncDb, response: Response) -> Health:
    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=_timeout())
    except Exception as error:
        logger.warning("health_check_failed", extra={"fields": {"dependency": "database", "error_type": type(error).__name__}})
        response.status_code = 503
        return Health(status="unavailable", checks={"database": "unreachable"})
    return Health(status="ok", checks={"database": "ok"})"""))
A(table(["Case", "Result", "Where tested"], [
    ["Database reachable", "200 <code>{\"status\":\"ok\",\"checks\":{\"database\":\"ok\"}}</code>", "unit test, Postgres test, CI smoke test, Compose"],
    ["Database unreachable (SQLite path / stopped container)", "503 <code>{\"status\":\"unavailable\",\"checks\":{\"database\":\"unreachable\"}}</code>", "unit test, Postgres test (503 within 5 s), CI outage step, Compose"],
    ["Database hangs", "503 after the timeout, not a hanging request", "unit test with a slow query"],
    ["Liveness while the DB is down", "200 – Docker marks the API unhealthy only after repeated readiness failures", "Compose outage test"],
], [140, 178, 150]))
A(figure("03-Evidence/40-health/02-database-down-and-recovery.png", "Compose: db stopped → /health 503 in about 2 s, liveness 200, container unhealthy; db started → 200 again without restarting the API", "saved log of a live run, rendered as an image"))

# 6 secrets
A(h1("6. Secrets and Configuration (A162.3)"))
A(ul([
    f"{link('01-Code/deploy/init-env.sh')} creates <code>.env</code> with random secrets (mode 600) and never overwrites an existing file; {link('01-Code/.env.example')} documents every variable with placeholders. <code>.env</code> is git-ignored.",
    "Compose uses <code>${POSTGRES_PASSWORD:?run ./deploy/init-env.sh to create .env}</code>, so it refuses to start without the secrets instead of starting with empty ones (" + link("03-Evidence/30-docker/01-compose-refuses-without-secrets.txt") + "). No secret is in a Dockerfile, an image layer or the compose file.",
    f"At start-up {link('01-Code/backend/src/ticket_api/config.py')} validates the configuration (JWT secret length, database URL scheme, number ranges) and stops with the names of the problems, never the values.",
    "The Grafana Postgres data source uses its own role <code>grafana_reader</code> that can only read <code>llm_usage</code> (" + link("03-Evidence/60-secrets/02-dashboard-role-least-privilege.txt") + ").",
    "CI generates throwaway secrets per run. gitleaks scans the whole history on every run; it stopped " + run_link(3) + " on a false positive (the public CPython GPG key id that the python base image puts in the environment), which I allowed by its exact fingerprint in " + link(".gitleaksignore") + " without weakening the rule.",
    "My local scan (" + link("03-Evidence/60-secrets/01-secret-scan.txt") + ") found no key patterns in tracked files or history, and none of the six real secret values from <code>.env</code> in any commit.",
]))

# 7 observability
A(h1("7. Logging, Metrics and Tracing (A161)"))
A(p(f"All observability code is in one package, {link('01-Code/backend/src/ticket_api/observability/')}, so the routes did not change apart from wrapping the LLM provider."))
A(h2("7.1 Structured logs"))
A(p(f"Every log line is one JSON object ({link('01-Code/backend/src/ticket_api/observability/logs.py')}) with <code>ts</code>, <code>level</code>, <code>event</code>, <code>request_id</code> and, when a span is active, <code>trace_id</code>/<code>span_id</code>. A pure ASGI middleware ({link('01-Code/backend/src/ticket_api/observability/middleware.py')}) accepts a safe <code>X-Request-ID</code> or creates one, returns it on every response and writes one <code>http_request</code> line with the route template (not the real path), status and duration. Errors are logged with the exception type and stack frames (file:line only), without the message, because a message can contain SQL parameters. Ticket text, e-mail addresses, tokens and query strings are never logged; the privacy scan checked this on real data ({link('03-Evidence/50-observability/02-privacy-scan.txt')})."))
A(code('{"ts":"2026-12-07T06:27:24.553+00:00","level":"INFO","logger":"ticket_api.llm","event":"llm_call","operation":"triage",\n "provider":"groq","model":"openai/gpt-oss-20b","status":"ok","input_tokens":700,"output_tokens":119,"latency_ms":2670,\n "estimated_cost_usd":0.00016184,"request_id":"f4e6d6e1e617701e3ad025dfa911c5d2","trace_id":"b3d0ddc7a76f522c2eda3f5368b53085"}'))
A(h2("7.2 Metrics"))
A(table(["Metric (Prometheus)", "Labels", "Used for"], [
    ["<code>ticket_api_http_requests_total</code>", "method, route, status", "request rate"],
    ["<code>ticket_api_http_errors_total</code>", "method, route, status_class (4xx/5xx)", "error count and rate"],
    ["<code>ticket_api_http_request_duration_seconds</code>", "method, route", "p50/p95/p99 latency"],
    ["<code>ticket_api_llm_requests_total</code>", "operation, model, status", "LLM calls and failures"],
    ["<code>ticket_api_llm_request_duration_seconds</code>", "operation, model", "LLM latency p95"],
    ["<code>ticket_api_llm_tokens_total</code>", "operation, model, direction", "input/output tokens"],
    ["<code>ticket_api_llm_estimated_cost_usd_total</code>", "operation, model", "estimated cost"],
], [190, 150, 128]))
A(p(f"Labels use route templates, never IDs or user data. <code>/metrics</code> is served on the API port only; the web proxy returns 404 for <code>/api/metrics</code> ({link('03-Evidence/50-observability/07-metrics-excerpt.txt')})."))
A(h2("7.3 Daily LLM usage and cost"))
A(p(f"Every model call (triage, chat, agent) goes through <code>ObservedProvider</code> ({link('01-Code/backend/src/ticket_api/observability/llm.py')}), which creates the LLM span, records the metrics, writes the <code>llm_call</code> log line and stores one row in the new table <code>llm_usage</code> (time, operation, model, status, tokens, latency, estimated cost, request id, trace id – no text). If storing fails, the user's request still succeeds. <code>GET /ops/llm-usage?days=7</code> (agents only) returns the totals per day and model."))
A(table(["Pricing assumption", "Value"], [
    ["Source", f'<a href="https://console.groq.com/docs/models">console.groq.com/docs/models</a>, read on 7 Dec 2026, stored in {link("01-Code/backend/src/ticket_api/observability/pricing.json")}'],
    ["openai/gpt-oss-20b", "$0.17 per 1M input tokens, $0.36 per 1M output tokens"],
    ["openai/gpt-oss-120b", "$0.33 / $0.71 per 1M tokens"],
    ["Free tier", "my account is on the free tier, so the billed amount is $0; the numbers estimate what the same traffic would cost on the paid tier"],
    ["Not included", "cached-input discounts (no cached rate shown); unknown models are reported with <code>priced: false</code>"],
], [130, 338]))
A(p(f"Result for 7 December ({link('03-Evidence/50-observability/08-ops-llm-usage-report.txt')}): 13 calls (7 triage, 6 chat), 0 errors, 6,373 input + 2,068 output = 8,441 tokens, average latency 1,618 ms, estimated cost $0.00183."))

# 8 trace
A(h1("8. Example Trace: API Request to the LLM Call"))
A(p(f"With <code>OTEL_EXPORTER_OTLP_ENDPOINT</code> set, the API exports spans to Jaeger ({link('01-Code/backend/src/ticket_api/observability/tracing.py')}). FastAPI and SQLAlchemy are instrumented; the LLM call is a CLIENT span named <code>chat openai/gpt-oss-20b</code> with OpenTelemetry <code>gen_ai.*</code> attributes. A server-span hook removes the query string, client IP and user agent. Health and metrics requests are not traced."))
A(figure("03-Evidence/70-demo/03-jaeger-llm-span-of-demo-triage.png", "the trace of a triage request from the demo: POST /tickets/{ticket_id}/triage (3.04 s) → connect and SELECT spans → LLM span 2.95 s with 697 input and 134 output tokens, latency and estimated cost", "live, real model"))
A(table(["Span attribute", "Example value"], [
    ["gen_ai.system / gen_ai.operation.name", "groq / chat"],
    ["gen_ai.request.model / gen_ai.response.model", "openai/gpt-oss-20b"],
    ["gen_ai.usage.input_tokens / output_tokens", "697 / 134"],
    ["llm.latency_ms", "2929"],
    ["llm.estimated_cost_usd", "0.00016673 (I rounded the value to 10 decimals after I saw float noise in this span)"],
    ["llm.operation / llm.status", "triage / ok"],
], [210, 258]))
A(p("The same <code>trace_id</code> is in the <code>http_request</code> and <code>llm_call</code> log lines and in the <code>llm_usage</code> row, so I can go from a log line or a cost row straight to the trace."))

# 9 dashboard
A(h1("9. Dashboard and Log Queries (A162.4)"))
A(p(f"Grafana is provisioned from files ({link('01-Code/deploy/grafana/')}), so the dashboard exists after <code>compose up</code> without clicking. It has an API row (errors in the time range by 4xx/5xx, error rate by route, request rate, p95 by route, p50/p95/p99) and an LLM row (LLM p95 latency by operation, calls by status, tokens, estimated cost, today's totals and a table and bar charts of tokens and cost per day from <code>llm_usage</code>)."))
A(figure("03-Evidence/50-observability/04-grafana-dashboard.png", "Grafana dashboard after the traffic runs, including the database outage (5xx) and real LLM calls", "live"))
A(p(f"Without Grafana the same questions can be answered from the logs ({link('01-Code/RUNBOOK.md')} section 3). I tested every query on the running stack; my first version used plain <code>jq</code> and broke on the plain-text start-up lines of alembic and uvicorn, so the queries now use <code>jq -R 'fromjson? | ...'</code>."))
A(code("""docker compose logs --no-log-prefix api | jq -cR 'fromjson? | select(.event=="http_request" and .status>=500) | {ts,route,status,request_id,trace_id}'
docker compose logs --no-log-prefix api | jq -sR '[split("\\n")[] | fromjson? | select(.event=="llm_call")]
  | group_by(.ts[0:10]) | map({day:.[0].ts[0:10], calls:length, tokens:(map(.input_tokens+.output_tokens)|add), usd:(map(.estimated_cost_usd)|add)})'"""))
A(figure("03-Evidence/50-observability/06-json-logs-and-queries.png", "JSON log lines and jq queries: errors by route, p95 latency by route, LLM calls, tokens and cost per day", "saved log of a live run, rendered as an image"))

# 10 tests
A(h1("10. Test Results"))
A(p("I did not remove or weaken any Day 17 test. Two existing assertions changed because I deliberately changed the <code>/health</code> response (it now names the checked dependency; the assertion is still an exact match), and the authorization matrix gained the two new routes."))
A(table(["Suite", "Result", "Evidence"], [
    ["Backend (SQLite)", "538 passed (501 from Day 17 + 37 new), branch coverage 98 % (CI gate 90 %)", link("03-Evidence/10-tests/01-full-regression.txt")],
    ["Backend on PostgreSQL 17", "5 passed (migrations up/down/up, health 200/503, daily report, read-only role)", link("03-Evidence/10-tests/02-postgres-tests-local.txt")],
    ["LLM and agent activities", "24 + 5 passed", link("03-Evidence/10-tests/01-full-regression.txt")],
    ["Frontend", "101 passed; oxlint and tsc clean", link("03-Evidence/10-tests/01-full-regression.txt")],
    ["Playwright", "15 passed", link("03-Evidence/10-tests/01-full-regression.txt")],
    ["Lint / format", "ruff check clean, 99 files formatted", link("03-Evidence/10-tests/01-full-regression.txt")],
    ["CI", "run 6 green on the final code; runs 3–5 red as intended by the gates", run_link(6)],
    ["Compose / clean clone / outage", "all healthy in 17 s; 503 during outage; recovery", link("03-Evidence/30-docker/04-clean-clone-compose-up.txt")],
], [110, 220, 138]))
A(p("New backend tests (" + link("01-Code/backend/tests/test_observability.py") + ") cover: health 200/503/timeout and liveness; configuration checks; request ids (safe, unsafe, on errors); log content without query text or exception messages; metrics by route without leaks; the trace from the API to the LLM span with tokens; spans without ticket text, tokens, IP or user agent; provider errors per attempt; the chat stream; pricing; the recorder failing safely; agent runs; the daily report."))
A(figure("03-Evidence/10-tests/01-full-regression.png", "final local regression after the CI demo was reverted", "saved log of a live run, rendered as an image"))

# 11 runbook + demo
A(h1("11. Runbook and Demo"))
A(p(f"The runbook ({link('01-Code/RUNBOOK.md')}) covers the service list and ports, the first start from a clean clone, stop/start/restart/deploy, where the logs are and the queries for them, a troubleshooting table (missing <code>.env</code>, port in use, API unhealthy, 502 from the proxy, migrations, AI unavailable, Grafana empty), backup and restore of the database, the CI pipeline, and the steps for a later Azure Container Apps deployment."))
A(p(f"Demo: <a href=\"{VIDEO}\">video in my Drive</a> (private until I share it) and {link('03-Evidence/70-demo/Day-18-FS10-demo.webm', 'Day-18-FS10-demo.webm')} (67 s, recorded with Playwright from the running Compose stack, no captions): sign-in, creating a ticket and asking the AI for a triage suggestion (real model, 831 tokens), the health endpoint, the Grafana dashboard and the Jaeger trace of exactly that triage request."))
A(figure("03-Evidence/70-demo/01-ai-triage-in-compose-app.png", "frame from the demo: AI triage suggestion in the application running in Compose", "live, real model"))

# 12 traceability
A(h1("12. Requirement Traceability and Evidence Mapping"))
rows = [
    ["CI on PR and push: lint, tests, build", ".github/workflows/ci.yml", "03-Evidence/20-ci/03-run2-green.png", "all six jobs run and pass on the PR", "Done"],
    ["Failing test blocks CI, then restored", "commits 8333865, 8889f55 and their reverts", "03-Evidence/20-ci/05-run5-failing-test-blocks.txt", "test failure → job and workflow red, Docker skipped; green after revert", "Done"],
    ["Caching", ".github/workflows/ci.yml", "03-Evidence/20-ci/03-run2-green.txt", "uv/npm/Playwright/model/Docker caches", "Done"],
    ["Multi-stage uv Dockerfile", "01-Code/backend/Dockerfile", "03-Evidence/30-docker/05-image-size-and-contents.txt", "build vs runtime size, no tools in runtime, non-root", "Done"],
    ["Compose api + db + web with Postgres", "01-Code/compose.yaml", "03-Evidence/40-health/01-compose-healthy.txt", "all services healthy, health-gated start", "Done"],
    ["Works from a clean clone", "01-Code/deploy/init-env.sh", "03-Evidence/30-docker/04-clean-clone-compose-up.txt", "fresh clone, no-cache build, up, smoke test", "Done"],
    ["Health endpoint with DB check", "01-Code/backend/src/ticket_api/routers/system.py", "03-Evidence/40-health/02-database-down-and-recovery.txt", "200 healthy, 503 unhealthy, recovery", "Done"],
    ["No hard-coded secrets", "01-Code/compose.yaml", "03-Evidence/60-secrets/01-secret-scan.txt", "no secret values in files or history", "Done"],
    ["Structured logs with request/trace ids", "01-Code/backend/src/ticket_api/observability/logs.py", "03-Evidence/50-observability/06-json-logs-and-queries.txt", "JSON lines with ids, no content", "Done"],
    ["Metrics incl. LLM latency and tokens", "01-Code/backend/src/ticket_api/observability/metrics.py", "03-Evidence/50-observability/07-metrics-excerpt.txt", "counters and histograms exposed", "Done"],
    ["Daily LLM usage and cost, pricing documented", "01-Code/backend/src/ticket_api/routers/ops.py", "03-Evidence/50-observability/08-ops-llm-usage-report.txt", "per-day tokens, latency, cost, price source", "Done"],
    ["Trace API → LLM with latency and tokens", "01-Code/backend/src/ticket_api/observability/tracing.py", "03-Evidence/50-observability/05-jaeger-trace-api-to-llm-span.png", "one trace across both, attributes shown", "Done"],
    ["Dashboard / log queries", "01-Code/deploy/grafana/dashboards/ticket-app.json", "03-Evidence/50-observability/04-grafana-dashboard.png", "errors, latency, LLM latency, daily tokens and cost", "Done"],
    ["Traces and logs are safe", "01-Code/backend/src/ticket_api/observability/tracing.py", "03-Evidence/50-observability/02-privacy-scan.txt", "no secrets, ticket text or e-mails", "Done"],
    ["Runbook", "01-Code/RUNBOOK.md", "01-Code/RUNBOOK.md", "start, stop, restart, logs, troubleshooting", "Done"],
    ["Day 17 functionality kept", "01-Code/backend/tests/", "03-Evidence/10-tests/01-full-regression.txt", "all earlier tests still pass", "Done"],
    ["Cloud deployment (optional)", "01-Code/RUNBOOK.md", "–", "steps documented only", "Not done – needs my Azure account"],
]


def cell_link(v):
    if v.startswith(("01-", "02-", "03-", ".github", ".gitleaks")):
        return link(v, v.split("/")[-1] or v)
    return esc(v)


A(table(["Requirement", "Implementation", "Evidence", "What it proves", "Status"], [[esc(r[0]), cell_link(r[1]), cell_link(r[2]), esc(r[3]), esc(r[4])] for r in rows], [100, 100, 108, 100, 60]))
A(p(f"Full evidence list: {link('03-Evidence/evidence-index.md')}."))

# 13 challenges and deviations
A(h1("13. Challenges, Resolutions and Deviations"))
A(table(["Challenge", "Resolution"], [
    ["CI run 1 failed at set-up: <code>astral-sh/setup-uv@v10</code> does not exist (that action only publishes full version tags) and gitleaks could not read the PR", "pinned <code>v10.4.2</code>; gave the secrets job <code>pull-requests: read</code>"],
    ["Log lines had no request id: the formatter read the context variable too late", "a log record factory stamps request id and trace id when the record is created"],
    ["Spans contained the test client's user agent and the query string", "server-span hook overwrites these attributes with the path or \"redacted\""],
    ["502 from nginx after the API container was re-created (nginx kept the old IP)", "Docker DNS resolver with a variable <code>proxy_pass</code>, verified with a forced re-create"],
    ["Clean clone in <code>/private/tmp</code> failed (folder not shared with Docker Desktop)", "repeated from my home folder; both logs kept"],
    ["gitleaks blocked run 3 on the public CPython GPG key id", "reviewed and allowed by exact fingerprint, rule unchanged"],
    ["First failing-test demo stopped at lint (E501)", "kept as evidence of the lint gate, repeated with a shorter comment"],
    ["Runbook jq queries broke on plain-text start-up lines", "<code>jq -R 'fromjson? | ...'</code>, tested on the running stack"],
    ["Reverting the demo commits also removed two evidence files that had been committed together with the demo change", "restored both from that commit; since then the demo change and other files are never committed together"],
], [234, 234]))
A(table(["Deviation", "Reason", "What would be needed"], [
    ["No cloud deployment (Azure Container Apps)", "no Azure account or CLI in my environment; I did not want to create paid resources", "my Azure account and approval; steps are in the runbook"],
    ["Failing checks are shown on the PR but not enforced by GitHub", "branch protection/rulesets are not available for private repos on GitHub Free (403)", "make the repository public or use GitHub Pro – my decision"],
    ["CI screenshots are rendered <code>gh</code> CLI output, not browser screenshots", "the private repo's Actions pages need my signed-in browser", "I can add browser screenshots myself if the reviewer wants them"],
    ["Videos not yet watched", "learner activity", "viewing plan in " + link("02-Documentation/training-videos.md")],
], [140, 178, 150]))

# 14 AI usage
A(h1("14. AI Usage"))
A(p(f"I used Claude Code (Anthropic) in the terminal for this day: it inspected the Day 17 code, wrote the specification draft, the code, tests, Dockerfiles, Compose and CI files, ran the tests and the Compose stack, debugged the failures listed in section 13, captured the evidence and drafted this document. Cursor and OpenCode were not used because the curriculum does not name them for FS10. Inside the application the runtime model is Groq <code>openai/gpt-oss-20b</code>; it was called 13 times on 7 December for the observability runs and the demo. Decisions that stay with me: the review of PR #1 and whether to merge, the cloud deployment, the branch-protection plan, and checking that this document matches my own understanding. Details: {link('02-Documentation/ai-usage-log.md')}."))

# 15 videos + knowledge
A(h1("15. Training Videos and Knowledge Check Preparation"))
A(p(f"I have not watched the three videos yet; the viewing plan with the chapter ranges is in {link('02-Documentation/training-videos.md')}."))
A(table(["Activity", "Video", "Range", "Status"], [
    ["A159", '<a href="https://www.youtube.com/watch?v=0PbxpIao_EU">GitHub Actions Tutorial for Beginners – CI/CD Pipeline from Scratch (2026)</a>, Thetips4you, 20:39', "first 15 min (0:00–16:00 covers caching and deployment pipelines)", "pending"],
    ["A160", '<a href="https://www.youtube.com/watch?v=iukOehU5aF4">Python FastAPI Tutorial: Full Course for Beginners</a>, Corey Schafer, 14:23:36', "13:04:21–14:23:36 “Deploy with Docker – Serverless Containers and Custom Domain”", "pending"],
    ["A161", '<a href="https://www.youtube.com/watch?v=_VpBU0tynoM">OpenTelemetry Crash Course: Traces, Metrics &amp; Logs</a>, Thetips4you, 20:51', "first 10 min (observability, three pillars, OTel architecture)", "pending"],
], [50, 220, 150, 48]))
A(table(["Knowledge-check topic", "Where I can see it in my project"], [
    ["Why multi-stage builds", "web image 82 MB instead of 442 MB; no uv, compilers or tests in the API runtime image"],
    ["What a health endpoint should check", "<code>/health</code> checks the database with a timeout and returns 503; <code>/health/live</code> only the process"],
    ["Trace vs log", "one trace shows the timing tree API → DB → LLM; logs are single events; <code>trace_id</code> links them"],
    ["CI green but deploy fails on a missing env var", "config validation at start-up, <code>${VAR:?}</code> in Compose, <code>.env.example</code>, CI checks that Compose refuses without secrets"],
], [170, 298]))

# 16 conclusion
A(h1("16. Rubric Self-Check and Conclusion"))
A(table(["Rubric criterion", "Evidence", "Self-score (unofficial)"], [
    ["CI completeness", "6 jobs, caching, real runs, failing test blocks", "4"],
    ["Reproducible deployment", "clean clone, health-gated Compose, runbook", "4"],
    ["Secret handling", "<code>.env</code> generator, fail-fast, config check, scans, least-privilege role", "4"],
    ["Observability", "logs, metrics, traces, daily LLM cost, dashboard", "4"],
    ["Runbook", "start/stop/logs/troubleshooting/backup, tested queries", "4"],
], [130, 270, 68]))
A(p("The official scores come from the reviewer. Merge enforcement on GitHub and a cloud deployment are the two parts that depend on decisions and accounts outside the code."))
A(table(["Deliverable", "Where", "Status"], [
    ["Code, CI, Docker, observability", f'<a href="{PR}">PR #1</a>, branch <code>{BRANCH}</code>', "Completed – Pending Review (not merged)"],
    ["Evidence", link("03-Evidence/evidence-index.md"), "Completed"],
    ["Runbook", link("01-Code/RUNBOOK.md"), "Completed"],
    ["This document", "Google Doc", "Completed – Pending Review (not submitted)"],
], [130, 220, 118]))
A(p("<b>Remaining actions for me:</b> watch the three videos and write my own notes and the A161 sketch; take the knowledge check (≥ 80 %); review PR #1 and decide about merging; decide about the repository visibility or plan for enforced checks; decide whether to deploy to Azure; read this document and correct anything that does not match my understanding; add the table of contents and page numbers (Insert menu); reviewer scores and LMS submission."))

doc = (
    '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Day 18</title>'
    "<style>body{font-family:Arial;font-size:10.5pt} h1{font-size:16pt} h2{font-size:13pt} code{font-family:Courier New}</style>"
    "</head><body>" + "\n".join(parts) + "</body></html>"
)
Path(out_path).write_text(doc, encoding="utf-8")
print(f"wrote {out_path}: {len(doc) // 1024} KB, {figure_no} figures")
