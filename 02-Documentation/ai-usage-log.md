# Day 18 – AI usage log

Tool used: **Claude Code** (Anthropic, model Opus 5.5) in the terminal, working autonomously under the learner's standing
permission (workspace `CLAUDE.md`, 2026-12-01). Cursor and OpenCode were not used: the curriculum does not name them for
Day 18. No other AI tool was used. The runtime LLM inside the application is Groq `openai/gpt-oss-20b` (learner's Day 14
decision); it was called for real only in the observability runs and the demo (13 calls on 2026-12-07: 7 triage, 6 chat; 8,441 tokens; estimated $0.0018 at paid-tier prices; billed $0 on the free tier).

| Step | What Claude Code did | Human decision / review |
|---|---|---|
| Inspection | Read the Day 17 repo, branch, PR, handoff and curriculum rows A158–A163; ran the baseline suite on the copy | – |
| Plan | Spec `01-Code/specs/006-ship-the-app/spec.md` and the brief; chose Compose + Postgres + Jaeger/Prometheus/Grafana; local deployment instead of Azure | Learner's request set the scope; the cloud decision is pending with the learner |
| Code | Health/readiness endpoints, config validation, JSON logs, request ids, metrics, OpenTelemetry spans, `ObservedProvider`, `llm_usage` + migration, `/ops/llm-usage`, Postgres support, Dockerfiles, nginx config, Compose, Grafana provisioning, CI workflow, scripts | Learner reviews the PR; nothing merged |
| Tests | 37 new backend tests, 5 Postgres tests; changed 2 existing assertions for the deliberate `/health` contract change and added 2 routes to the authorization matrix | Learner to confirm the contract change |
| Debugging | Found and fixed: request id read at format time (log record factory), stack field showing source lines, `testclient`/user agent in spans, nginx 502 after the API container was re-created, `setup-uv@v10` tag that does not exist, gitleaks job permissions, Docker Desktop cannot mount files from `/private/tmp` | – |
| Evidence | Ran all commands, CI, Compose, outage tests, traffic, privacy scan; took screenshots with headless Chromium (Playwright) | Learner to look through the figures |
| Pricing | Read the Groq models page through a web-fetch helper; values written to `pricing.json` with source and date | Learner may check the prices again |
| Videos | Read titles, lengths and chapters from the YouTube page data; wrote viewing ranges and preparation notes | Videos not watched by Claude Code; learner watches them |
| Document | Drafted the Google Doc in the learner's first-person voice from the evidence | Learner reads and corrects it |

Not done by AI on the learner's behalf: watching the videos, the knowledge check, the A161 sketch in own words, the merge
decision, the reviewer's rubric scores, LMS submission.
