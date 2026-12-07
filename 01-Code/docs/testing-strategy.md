# Testing strategy and safe refactor (Day 16, FS08)

![Test pyramid](../../02-Documentation/diagrams/test-pyramid.png)

## Layers

| Layer | Count | Tools | What it proves | Runtime |
|---|---|---|---|---|
| Backend unit | 113 | pytest, fakes, `httpx.MockTransport` | triage retry/repair/fallback rules, golden behaviour, provider error mapping, PII masking, SLA maths, approved-write executor | seconds |
| Backend integration | 340 | FastAPI `TestClient`, SQLite test DB (file from migrations, or in-memory), MCP subprocess | routes, persistence, 401/403 matrix, ownership, approval flow, MCP tools, agent loop with a scripted model | ~55 s with unit tests |
| Frontend component | 91 | Vitest, Testing Library, fetch mocked | pages and forms by role and label, errors, loading, approval card, edit form | seconds |
| Activities | 29 | pytest, fake clients | Day 14/15 activity scripts | < 1 s |
| End to end | 14 | Playwright (Chromium, headless) | real browser + real API + real DB; stub model provider | ~24 s per run |

Most failures should be caught low in the pyramid, where tests are fast and point to one function. The few E2E
tests cover the workflows a person must always be able to do (create, update, close, triage, assistant).
In this API-centred backend the integration layer is larger than the unit layer: the authorization matrix alone is 76
parametrized cases, and permissions can only be proven through the real routes.

## Fixtures (backend `tests/conftest.py`)

| Fixture | Scope | Provides | Isolation |
|---|---|---|---|
| `settings` (autouse) | test | random `JWT_SECRET`, no `GROQ_API_KEY`, `AI_MAX_RETRIES=2` | env reset by monkeypatch |
| `no_external_network` (autouse) | test | blocks DNS lookups and connections to non-loopback hosts; returns the attempts | monkeypatch restored after each test |
| `db` | test | SQLite **file** in `tmp_path`, built by the Alembic migrations | new file per test |
| `memory_engine` / `memory_db` | test | **in-memory** SQLite (`sqlite://`, `StaticPool`, foreign keys on), schema from the models | new database per test; `drop_all` + `dispose` after |
| `anonymous` / `memory_client` | test | `TestClient` with `get_session`, `get_provider`, `get_agent_client` overridden | overrides cleared after the test |
| `people` / `users` | test | owner, other employee, support agent with JWT headers | per test database |
| `provider` | test | `FakeProvider` (scripted answers, records calls) | new object per test |
| `client`, `make_ticket`, `ids`, `ticket`, `groq_over` | test | signed-in client, ticket factories, controlled agent data, real Groq provider over scripted HTTP | per test |

The file database is kept for tests that need a real file (MCP server subprocesses read it) and to test the migrations;
the in-memory database is used by `test_crud_integration.py`. No test uses the development database
(`ticket_api.db`): `test_memory_database_is_separate_from_the_application_database` checks the URL, and every
fixture is function-scoped. `test_each_test_starts_with_an_empty_database` runs twice and fails if data leaked.

## Mocking strategy

| External dependency | How it is replaced | Where | Why there |
|---|---|---|---|
| LLM provider in routes | `FakeProvider` via `app.dependency_overrides[get_provider]` | `conftest.py`, `test_ai_routes.py` | tests our code, not the model |
| LLM HTTP (triage) | real `GroqProvider` + Groq SDK, `httpx.MockTransport` answers (200, invalid JSON, 400 schema rejection, timeout, 429 retry-after, 500, 401) | `test_llm_mocking.py`, `test_ai_provider.py` | the SDK's error mapping and our retries run for real |
| LLM HTTP (agent) | OpenAI client with `httpx.MockTransport` scripted chat completions | `agent_fakes.py`, `test_agent_api.py` | the real Agents SDK loop and MCP server run |
| Backoff sleeps and clock | injected `sleep` recorder and `FakeClock` | `test_ai_triage.py`, `test_llm_mocking.py` | no real waiting; waits are asserted |
| MCP server (executor failure paths) | small async context manager fakes | `test_agent_executor.py` | start failures cannot be produced reliably otherwise |
| Network | `no_external_network` autouse guard | `conftest.py` | proves no test can reach Groq: `test_an_accidental_real_groq_call_is_blocked_before_it_leaves_the_machine` |
| Model in E2E | local stub provider (`e2e/stub_provider.mjs`) | Playwright config | deterministic browser tests |

Determinism: no test calls a real provider (no key in the test environment, network blocked); all model answers,
errors, waits and clocks are scripted; ticket data is created per test; E2E runs use a fresh temporary database each
run and unique titles per test; Playwright runs with `--retries=0`, so a flaky test fails the run.

## Playwright

`frontend/e2e/ticket-lifecycle.spec.ts` (API 8023 / UI 5177, own database):

| Flow | Steps | Assertions |
|---|---|---|
| 1 create | sign in, fill the create form (title, description, priority high), submit | confirmation link, card with status open and priority high, detail page, after reload + sign-in still there |
| 2 update | ticket created through the API, open from the list, Edit ticket, change title and priority, save | "Ticket saved.", new heading, priority high, after reload + sign-in still there, API returns the new values |
| 3 close | ticket created through the API, open, in progress → resolved → closed | each "Status changed to …", badge, "No status changes are available", after reload + sign-in still closed, API `allowed_transitions: []` |

The access token is kept in memory only (Day 12 security rule), so a reload signs the person out; "persists after
refresh" therefore means reload, sign in again, open the ticket and check it. `e2e-stability.sh` runs the whole
suite N times with fresh databases and separate reports.

## Safe refactor of the AI triage module

Rules followed: golden characterization tests recorded before any change (20 scenarios, `tests/data/triage_golden.json`);
one proposal per commit; targeted tests (99) after each step; full regression after the last step; no test, prompt,
schema or API changed.

| Measure (radon / ast) | Before (9ec8866) | After |
|---|---|---|
| `TriageService.suggest` cyclomatic complexity | 14 (C) | 2 (A) |
| `suggest` length | 67 lines | 14 lines |
| Highest complexity in the module | 14 | 9 (`_run_attempts`) |
| Longest function | 67 lines | 36 lines (`_run_attempts`) |
| Average complexity (triage + records, radon) | 3.69 | 3.05 |
| Maintainability index (radon mi) | 46.23 | 45.11 (slightly lower) |
| File length | 226 lines | 253 lines |
