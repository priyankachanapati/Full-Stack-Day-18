# Day 18 – training videos: viewing plan and preparation notes

Status: **not watched yet** (learner activity). Titles, channels, durations, dates and chapters below were read from
the YouTube pages on 2026-12-07 (page data, not by watching). The notes are preparation notes that link each section
to what is in this repository; they are not a summary of the videos. After watching, I add my own observations in
the last column and change the status.

| # | Video | Channel | Length | Published | Curriculum range | Status |
|---|---|---|---|---|---|---|
| A159 | [GitHub Actions Tutorial for Beginners – CI/CD Pipeline from Scratch (2026)](https://www.youtube.com/watch?v=0PbxpIao_EU) | Thetips4you | 20:39 | 2026-02-24 | first 15 min (runtime "not verified" in the workbook; it is 20:39) | pending |
| A160 | [Python FastAPI Tutorial: Full Course for Beginners – Build a Full-Stack Web App](https://www.youtube.com/watch?v=iukOehU5aF4) | Corey Schafer | 14:23:36 | 2026-04-30 | 13:04:21–14:23:36 (80 min) | pending |
| A161 | [OpenTelemetry Crash Course: Traces, Metrics & Logs](https://www.youtube.com/watch?v=_VpBU0tynoM) | Thetips4you | 20:51 | 2026-07-13 | first 10 min (runtime "not verified"; it is 20:51) | pending |

## A159 – GitHub Actions (suggested 0:00–16:00, ~16 min)

| Chapter | Why it matters here | Where in this repo |
|---|---|---|
| 0:30 What is GitHub Actions? | workflow → jobs → steps, runners, triggers | `.github/workflows/ci.yml` (`on: pull_request / push / workflow_dispatch`) |
| 2:00 Creating your first CI pipeline | checkout, set up the language, install, test | jobs `backend`, `frontend` |
| 6:40 Adding caching for faster builds | dependency caches keyed by the lock file | `setup-uv enable-cache`, `setup-node cache: npm`, `actions/cache` for Playwright and the model, Docker `type=gha` layer cache |
| 9:40 Matrix builds | the same job for several versions | not used: one Python and one Node version are deployed; a matrix would only add minutes |
| 12:15 Deployment pipelines | jobs that depend on other jobs (`needs`) | `docker` job `needs: [backend, postgres, frontend, e2e, secrets]` |
| 16:00–20:39 Try it yourself, Recap | optional | – |

Check for this activity: "workflow runs lint, tests and build on PR; failing test blocks merge" → Day 18 document, CI section.

## A160 – Deploy with Docker (13:04:21–14:23:36, 80 min; the last chapter of the course)

The chapter list gives only the title "Deploy with Docker – Serverless Containers and Custom Domain"; the sub-topics
are not listed on the page. What to look for while watching, and where the same idea is in this repository:

- Dockerfile for a FastAPI app with **uv** and **multi-stage** builds → `01-Code/backend/Dockerfile` (build stage with
  `uv sync --locked --no-dev`, runtime stage without uv, non-root user).
- Running with Postgres locally (**docker compose**) → `01-Code/compose.yaml` (health-gated `depends_on`).
- Environment variables and secrets in the container → `.env` from `deploy/init-env.sh`, `${VAR:?}` in Compose,
  config check in `backend/docker/entrypoint.sh`.
- Serverless container platform and custom domain → not done (no Azure account); outline in `01-Code/RUNBOOK.md` §6.
- The previous chapter, 11:33:16 "Deploy to a VPS – Security, Nginx, SSL, and Custom Domain", explains the nginx reverse
  proxy idea used by the `web` container (optional, outside the curriculum range).

## A161 – OpenTelemetry (suggested 0:00–10:00; optional 12:13–17:20)

| Chapter | Why it matters here | Where in this repo |
|---|---|---|
| 1:20 What is Observability? / 2:22 three pillars | traces vs metrics vs logs (knowledge-check Q3) | `observability/` package: `tracing.py`, `metrics.py`, `logs.py` |
| 3:48 What is OpenTelemetry? / 5:27 architecture / 6:51 API, SDK, Collector | the app uses the SDK and exports OTLP directly to Jaeger (no separate Collector) | `tracing.configure_provider()` |
| 7:55–12:13 Node.js demo | the demo is Node; this app is Python (same concepts) | – |
| 12:13 Starting Jaeger with Docker / 13:55 Viewing traces in Jaeger UI | optional, same tool as this lab | `jaeger` service, http://127.0.0.1:16686 |
| 18:25 OTel vs vendor SDKs | why OTel: one SDK, any backend | `gen_ai.*` attributes on the LLM span |

Practice activity (A161): "sketch which spans and metrics you would add" → done as the implemented span/metric list in
the Day 18 document; the learner should still write a short sketch in their own words.

## My notes after watching (to be written by me)

| Video | Watched on | Range watched | My key takeaways |
|---|---|---|---|
| A159 | | | |
| A160 | | | |
| A161 | | | |
