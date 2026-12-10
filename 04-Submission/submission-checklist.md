# Day 18 – FS10 submission checklist

Status: **Completed – Pending Review** (not submitted). Boxes marked [x] were checked by running them; [ ] are open.

## Lab A162 – Ship the App (rubric: average ≥ 3.5, no criterion below 3)
- [x] CI: lint, tests and image build on every PR and push to main (`.github/workflows/ci.yml`), caching, real runs on PR #1
- [x] A failing test turns the workflow red and skips the Docker job; restored afterwards (runs 5 and 6)
- [ ] Merge blocking by branch protection: not available for private repos on GitHub Free (403) – learner decides (public repo or Pro)
- [x] Multi-stage uv Dockerfile, frontend Dockerfile, Compose with api + db (PostgreSQL 17) + web, health checks
- [x] `compose up` from a clean clone (no-cache build, fresh volumes)
- [x] Health endpoint with DB check: 200 / 503, tested healthy and unhealthy (unit, Postgres, Compose, CI)
- [x] Secrets only from `.env` / environment; `${VAR:?}` fail-fast; config validation; gitleaks + local scan clean
- [x] Structured JSON logs with request and trace ids, no secrets / ticket text / e-mails
- [x] Metrics: requests, errors, latency, LLM latency, tokens, estimated cost; daily usage and cost per day with documented prices
- [x] OpenTelemetry trace from the API request to the LLM call with latency and tokens (Jaeger)
- [x] Dashboard (Grafana) and log queries (jq) for errors, latency, LLM latency, daily tokens and cost
- [x] Runbook `01-Code/RUNBOOK.md` (start, stop, restart, logs, troubleshooting, backup, cloud outline)
- [ ] Cloud deployment (Azure Container Apps or another free tier): not done – needs the learner's account and approval

## Tests (all Day 17 tests kept)
- [x] Backend full suite + coverage gate, LLM activities, Postgres tests, frontend, Playwright – see `03-Evidence/10-tests/01-full-regression.txt`

## Documentation
- [x] Google Doc (first person), repository and PR links, figures, traceability, deviations
- [x] Demo recording `03-Evidence/70-demo/Day-18-FS10-demo.webm`
- [ ] Learner reads the Doc and corrects anything that does not match their own understanding

## Learner activities (cannot be done for the learner)
- [ ] A158 kickoff; A159/A160/A161 videos (`02-Documentation/training-videos.md`), own A161 sketch
- [ ] A163 knowledge check in the LMS (≥ 80 %); local notes: `04-Submission/Day-18-knowledge-check-notes.md` (git-ignored)
- [ ] Review PR #1 and decide about merging (never merged without the learner)
- [ ] Reviewer rubric scores; LMS submission; TOC and page numbers in the Doc (Insert menu)
