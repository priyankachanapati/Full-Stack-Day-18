"""Day 18: health, startup configuration, request ids, JSON logs, metrics, traces, LLM usage."""

import asyncio
import json
import logging
from datetime import UTC, datetime
from functools import lru_cache

import pytest
from ai_fakes import FakeProvider
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from test_tickets import assert_problem

from ticket_api import config
from ticket_api.ai.provider import ProviderError
from ticket_api.database import get_async_session, normalise_url
from ticket_api.main import app, get_now, get_provider
from ticket_api.models import LlmUsage, Ticket
from ticket_api.observability import pricing
from ticket_api.observability.llm import LlmCall, UsageRecorder, observe_agent_run
from ticket_api.observability.logs import JsonFormatter

TITLE = "Laptop does not start"
DESCRIPTION = "Reach me at asha.k@example.com or +44 20 7946 0958."
FIXED_NOW = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


@lru_cache
def spans() -> InMemorySpanExporter:
    """One in-memory exporter for the whole test run (the global provider can be set only once)."""
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return exporter


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    exporter = spans()
    exporter.clear()
    return exporter


@pytest.fixture
def agent(anonymous, people):
    anonymous.headers.update(people["agent"]["headers"])
    return anonymous


@pytest.fixture
def ticket(db, people) -> Ticket:
    item = Ticket(title=TITLE, description=DESCRIPTION, requester_id=people["owner"]["id"])
    db.add(item)
    db.commit()
    return item


def json_lines(caplog) -> list[dict]:
    formatter = JsonFormatter()
    return [json.loads(formatter.format(record)) for record in caplog.records]


# --- health -------------------------------------------------------------------------------------


def test_health_reports_the_database_check(anonymous):
    response = anonymous.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok"}}


def unreachable_database(tmp_path):
    """A SQLite file in a folder that does not exist: every connection attempt fails."""
    from conftest import use_database

    return use_database(f"sqlite:///{tmp_path}/missing/folder/ticket.db")


def test_health_is_503_when_the_database_is_unreachable(anonymous, tmp_path, caplog):
    unreachable_database(tmp_path)
    caplog.set_level(logging.WARNING, logger="ticket_api.health")
    response = anonymous.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"database": "unreachable"}}
    assert "sqlite" not in response.text.lower() and "missing" not in response.text
    [entry] = [e for e in json_lines(caplog) if e.get("event") == "health_check_failed"]
    assert entry["dependency"] == "database" and entry["error_type"] == "OperationalError"
    assert "missing" not in json.dumps(entry)  # no path or connection string in the log


def test_liveness_does_not_depend_on_the_database(anonymous, tmp_path):
    unreachable_database(tmp_path)
    response = anonymous.get("/health/live")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_a_hanging_database_fails_the_health_check_after_the_timeout(anonymous, monkeypatch):
    monkeypatch.setenv("HEALTH_TIMEOUT_SECONDS", "0.2")

    class Hanging:
        async def execute(self, _statement):
            await asyncio.sleep(30)

    async def hanging_session():
        yield Hanging()

    app.dependency_overrides[get_async_session] = hanging_session
    response = anonymous.get("/health")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "unreachable"}


# --- startup configuration ----------------------------------------------------------------------


def test_configuration_problems_are_listed_by_name_only():
    secret = "short-secret-value"
    found = config.problems(
        {
            "JWT_SECRET": secret,
            "DATABASE_URL": "mysql://user:pw@db/app",
            "ACCESS_TOKEN_MINUTES": "soon",
            "AI_MAX_RETRIES": "9",
        }
    )
    assert found == [
        "JWT_SECRET is missing or shorter than 32 characters",
        "DATABASE_URL must start with sqlite:// or postgresql://",
        "ACCESS_TOKEN_MINUTES must be a number",
        "AI_MAX_RETRIES must be between 0 and 5",
    ]
    assert secret not in " ".join(found) and "pw" not in " ".join(found)


def test_a_valid_configuration_has_no_problems():
    env = {"JWT_SECRET": "x" * 40, "DATABASE_URL": "postgresql+psycopg://u:p@db:5432/tickets"}
    assert config.problems(env) == []


def test_the_api_refuses_to_start_with_an_invalid_configuration(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "mysql://user:pw@db/app")
    with pytest.raises(config.ConfigError, match="DATABASE_URL must start") as error:
        with TestClient(app):
            pass
    assert "pw" not in str(error.value)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@db/t", "postgresql+psycopg://u:p@db/t"),
        ("postgresql://u:p@db/t", "postgresql+psycopg://u:p@db/t"),
        ("postgresql+psycopg://u:p@db/t", "postgresql+psycopg://u:p@db/t"),
        ("sqlite:///./ticket_api.db", "sqlite:///./ticket_api.db"),
    ],
)
def test_postgres_urls_use_psycopg_3(given, expected):
    assert normalise_url(given) == expected


# --- request ids and logs -----------------------------------------------------------------------


def test_a_safe_request_id_is_kept_and_returned(anonymous):
    response = anonymous.get("/health", headers={"X-Request-ID": "lab-check.42"})
    assert response.headers["X-Request-ID"] == "lab-check.42"


@pytest.mark.parametrize("unsafe", ["a" * 65, "id with spaces", "<script>", "x;rm -rf"])
def test_an_unsafe_request_id_is_replaced(anonymous, unsafe):
    returned = anonymous.get("/health", headers={"X-Request-ID": unsafe}).headers["X-Request-ID"]
    assert returned != unsafe and len(returned) == 32


def test_errors_also_carry_a_request_id(anonymous):
    response = anonymous.get("/tickets")
    assert_problem(response, 401)
    assert len(response.headers["X-Request-ID"]) == 32


def test_every_request_is_logged_with_the_route_template_and_no_query_text(agent, caplog):
    caplog.set_level(logging.INFO, logger="ticket_api.http")
    response = agent.get(
        "/knowledge/search?q=my+private+vpn+problem", headers={"X-Request-ID": "r1"}
    )
    assert response.status_code == 200
    [entry] = [e for e in json_lines(caplog) if e.get("event") == "http_request"]
    assert entry["route"] == "/knowledge/search"
    assert (entry["method"], entry["status"], entry["request_id"]) == ("GET", 200, "r1")
    assert entry["duration_ms"] >= 0
    assert "private" not in json.dumps(entry)


def test_log_lines_are_json_and_older_event_lines_become_fields(caplog):
    caplog.set_level(logging.INFO, logger="ticket_api.ai")
    logging.getLogger("ticket_api.ai").info("ai_triage %s", json.dumps({"status": "ok", "n": 2}))
    [entry] = json_lines(caplog)
    assert (entry["event"], entry["status"], entry["n"], entry["level"]) == (
        "ai_triage",
        "ok",
        2,
        "INFO",
    )
    assert {"ts", "logger", "request_id"} <= set(entry)


def test_unexpected_errors_are_logged_with_type_and_stack_but_not_the_message(
    client, monkeypatch, caplog
):
    caplog.set_level(logging.ERROR)

    def broken(*_args):
        raise RuntimeError("INSERT INTO tickets ... [parameters: ('secret ticket text',)]")

    monkeypatch.setattr("ticket_api.routers.tickets.to_ticket", broken)
    response = client.post(
        "/tickets", json={"title": "Laptop", "description": "secret ticket text"}
    )
    assert_problem(response, 500)
    entries = json_lines(caplog)
    error = next(e for e in entries if e.get("error_type") == "RuntimeError")
    assert "test_observability.py:" in error["stack"][-1] and "in broken" in error["stack"][-1]
    assert error["request_id"]
    assert all("secret ticket text" not in json.dumps(e) for e in entries)
    request_line = next(e for e in entries if e.get("event") == "http_request")
    assert (request_line["status"], request_line["level"]) == (500, "ERROR")


# --- metrics ------------------------------------------------------------------------------------


def metric(client, name: str, **labels) -> float:
    text = client.get("/metrics").text
    wanted = ",".join(f'{key}="{value}"' for key, value in labels.items())
    for line in text.splitlines():
        if line.startswith(f"{name}{{") and all(f'{k}="{v}"' in line for k, v in labels.items()):
            return float(line.rsplit(" ", 1)[1])
    return 0.0 if wanted else pytest.fail(f"{name} not found")


def test_request_count_errors_and_latency_are_measured_by_route(anonymous, people):
    labels = {"method": "GET", "route": "/tickets"}
    before = metric(anonymous, "ticket_api_http_requests_total", **labels, status="401")
    errors_before = metric(anonymous, "ticket_api_http_errors_total", **labels, status_class="4xx")
    latency_before = metric(anonymous, "ticket_api_http_request_duration_seconds_count", **labels)
    anonymous.get("/tickets")
    anonymous.get("/tickets", headers=people["owner"]["headers"])
    assert metric(anonymous, "ticket_api_http_requests_total", **labels, status="401") == before + 1
    assert (
        metric(anonymous, "ticket_api_http_errors_total", **labels, status_class="4xx")
        == errors_before + 1
    )
    assert (
        metric(anonymous, "ticket_api_http_request_duration_seconds_count", **labels)
        == latency_before + 2
    )


def test_metrics_contain_no_ids_query_text_or_personal_data(agent, ticket):
    agent.get(f"/tickets/{ticket.id}")
    agent.get("/knowledge/search?q=asha+secret+search")
    agent.post(f"/tickets/{ticket.id}/triage")
    text = agent.get("/metrics").text
    for leak in ("asha", "secret", "7946", TITLE, f'/tickets/{ticket.id}"'):
        assert leak not in text
    assert 'route="/tickets/{ticket_id}"' in text


# --- LLM calls: span, metrics, usage rows -------------------------------------------------------


def test_triage_creates_one_trace_from_the_api_request_to_the_llm_call(agent, db, ticket, exporter):
    response = agent.post(f"/tickets/{ticket.id}/triage", headers={"X-Request-ID": "triage-1"})
    assert response.status_code == 200
    finished = exporter.get_finished_spans()
    llm = next(s for s in finished if s.name == "chat fake-model")
    server = next(s for s in finished if s.name == "POST /tickets/{ticket_id}/triage")
    assert llm.context.trace_id == server.context.trace_id
    assert llm.parent is not None
    attributes = dict(llm.attributes)
    assert attributes["gen_ai.system"] == "fake"
    assert attributes["gen_ai.request.model"] == "fake-model"
    assert attributes["gen_ai.usage.input_tokens"] == 100
    assert attributes["gen_ai.usage.output_tokens"] == 40
    assert attributes["llm.operation"] == "triage"
    assert attributes["llm.latency_ms"] >= 0
    [row] = db.query(LlmUsage).all()
    assert (row.operation, row.model, row.status) == ("triage", "fake-model", "ok")
    assert (row.input_tokens, row.output_tokens, row.request_id) == (100, 40, "triage-1")
    assert row.trace_id == format(server.context.trace_id, "032x")


def test_spans_contain_no_ticket_text_query_text_or_bearer_token(agent, ticket, exporter, people):
    agent.post(f"/tickets/{ticket.id}/triage")
    agent.get("/knowledge/search?q=asha+secret+search")
    token = people["agent"]["headers"]["Authorization"].removeprefix("Bearer ")
    dumped = json.dumps(
        [{"name": s.name, **dict(s.attributes or {})} for s in exporter.get_finished_spans()],
        default=str,
    )
    for leak in (TITLE, "asha", "7946", "secret", token, "Bearer", "127.0.0.1", "testclient"):
        assert leak not in dumped
    assert "/knowledge/search" in dumped


def test_every_attempt_is_recorded_including_provider_errors(agent, db, ticket):
    timeout = ProviderError("timeout", retryable=True)
    app.dependency_overrides[get_provider] = lambda: FakeProvider(outputs=[timeout] * 3)
    response = agent.post(f"/tickets/{ticket.id}/triage")
    assert response.json()["status"] == "unavailable"
    rows = db.query(LlmUsage).all()
    assert [r.status for r in rows] == ["error:timeout"] * 3
    assert all(r.input_tokens == 0 for r in rows)


def test_chat_stream_records_tokens_and_a_span(agent, db, exporter):
    body = {"messages": [{"role": "user", "content": "My VPN keeps dropping"}]}
    response = agent.post("/chat", json=body)
    assert response.status_code == 200 and '"type": "done"' in response.text
    [row] = db.query(LlmUsage).all()
    assert (row.operation, row.status, row.input_tokens, row.output_tokens) == ("chat", "ok", 20, 5)
    llm = next(s for s in exporter.get_finished_spans() if s.name == "chat fake-model")
    assert llm.attributes["gen_ai.usage.output_tokens"] == 5
    server = next(s for s in exporter.get_finished_spans() if s.name == "POST /chat")
    assert llm.context.trace_id == server.context.trace_id
    assert "VPN" not in json.dumps(dict(llm.attributes))


def test_known_models_get_an_estimated_cost(monkeypatch, tmp_path):
    assert pricing.estimate("openai/gpt-oss-20b", 1_000_000, 0) == pytest.approx(0.17)
    assert pricing.estimate("openai/gpt-oss-20b", 1000, 500) == pytest.approx(
        (1000 * 0.17 + 500 * 0.36) / 1_000_000
    )
    assert pricing.estimate("unknown/model", 1000, 1000) == 0.0
    prices = tmp_path / "prices.json"
    prices.write_text(json.dumps({"models": {"fake-model": {"input": 2.0, "output": 4.0}}}))
    monkeypatch.setenv("LLM_PRICING_FILE", str(prices))
    pricing.table.cache_clear()
    try:
        assert pricing.estimate("fake-model", 500_000, 250_000) == pytest.approx(2.0)
    finally:
        monkeypatch.delenv("LLM_PRICING_FILE")
        pricing.table.cache_clear()


def test_a_failing_usage_store_never_breaks_the_request(caplog):
    def broken_factory():
        raise RuntimeError("database down")

    caplog.set_level(logging.WARNING, logger="ticket_api.llm")
    UsageRecorder(broken_factory).record(LlmCall("triage", "groq", "m"))
    assert "llm_usage_not_recorded" in caplog.text


def test_an_agent_run_is_recorded_with_its_tokens_or_its_failure(db, exporter):
    from sqlalchemy.orm import sessionmaker

    recorder = UsageRecorder(sessionmaker(bind=db.get_bind()))
    with observe_agent_run("groq", "openai/gpt-oss-20b", recorder) as call:
        call.input_tokens, call.output_tokens = 1200, 300
    with pytest.raises(TimeoutError):
        with observe_agent_run("groq", "openai/gpt-oss-20b", recorder):
            raise TimeoutError()
    rows = db.query(LlmUsage).order_by(LlmUsage.id).all()
    assert [(r.operation, r.status, r.input_tokens) for r in rows] == [
        ("agent", "ok", 1200),
        ("agent", "error:TimeoutError", 0),
    ]
    assert rows[0].estimated_cost_usd == pytest.approx((1200 * 0.17 + 300 * 0.36) / 1e6)
    llm = [s for s in exporter.get_finished_spans() if s.name == "chat openai/gpt-oss-20b"]
    assert [s.status.status_code.name for s in llm] == ["UNSET", "ERROR"]
    assert llm[0].attributes["gen_ai.usage.input_tokens"] == 1200


# --- daily usage and cost report ----------------------------------------------------------------


def add_usage(db, when: datetime, model: str, status: str, tokens: tuple[int, int], ms: int):
    cost = pricing.estimate(model, *tokens)
    db.add(
        LlmUsage(
            created_at=when,
            operation="triage",
            provider="groq",
            model=model,
            status=status,
            input_tokens=tokens[0],
            output_tokens=tokens[1],
            latency_ms=ms,
            estimated_cost_usd=cost,
        )
    )
    db.commit()


def test_daily_llm_usage_and_cost_per_model(agent, db):
    app.dependency_overrides[get_now] = lambda: FIXED_NOW
    model = "openai/gpt-oss-20b"
    add_usage(db, datetime(2026, 12, 7, 9, tzinfo=UTC), model, "ok", (1000, 500), 800)
    add_usage(db, datetime(2026, 12, 7, 10, tzinfo=UTC), model, "error:timeout", (0, 0), 2000)
    add_usage(db, datetime(2026, 12, 6, 23, tzinfo=UTC), model, "ok", (2000, 1000), 600)
    add_usage(db, datetime(2026, 12, 6, 8, tzinfo=UTC), "other/model", "ok", (10, 10), 100)
    add_usage(db, datetime(2026, 11, 1, 8, tzinfo=UTC), model, "ok", (9999, 9999), 100)  # too old
    report = agent.get("/ops/llm-usage?days=2").json()
    assert report["since"] == "2026-12-06" and report["days"] == 2
    assert [(r["day"], r["model"], r["requests"], r["errors"]) for r in report["rows"]] == [
        ("2026-12-07", model, 2, 1),
        ("2026-12-06", model, 1, 0),
        ("2026-12-06", "other/model", 1, 0),
    ]
    today = report["rows"][0]
    assert (today["input_tokens"], today["output_tokens"]) == (1000, 500)
    assert (today["avg_latency_ms"], today["max_latency_ms"]) == (1400, 2000)
    assert today["estimated_cost_usd"] == pytest.approx((1000 * 0.17 + 500 * 0.36) / 1e6)
    assert report["rows"][2]["priced"] is False and report["rows"][2]["estimated_cost_usd"] == 0
    assert report["total_tokens"] == 1500 + 3000 + 20
    assert report["pricing_source"].startswith("https://")
    assert {p["model"] for p in report["prices"]} >= {model}


def test_usage_report_days_are_validated(agent):
    assert_problem(agent.get("/ops/llm-usage?days=0"), 422)
    assert_problem(agent.get("/ops/llm-usage?days=91"), 422)


# --- setup switches -----------------------------------------------------------------------------


def test_traces_are_exported_only_when_an_otlp_endpoint_is_configured(monkeypatch):
    from ticket_api.observability import tracing

    installed = []
    monkeypatch.setattr(tracing.trace, "set_tracer_provider", installed.append)
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    assert tracing.configure_provider() is False and installed == []
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://jaeger:4318")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "ticket-api-test")
    assert tracing.configure_provider() is True
    [provider] = installed
    assert provider.resource.attributes["service.name"] == "ticket-api-test"
    provider.shutdown()


def test_logging_setup_is_json_by_default_text_on_request_and_idempotent(monkeypatch, tmp_path):
    from ticket_api.observability import logs

    root = logging.getLogger("ticket_api")
    ai = logging.getLogger("ticket_api.ai")
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(ai, "handlers", [])
    monkeypatch.setenv("AI_LOG_FILE", str(tmp_path / "ai.log"))
    logs.configure()
    logs.configure()
    assert len(root.handlers) == 1 and isinstance(root.handlers[0].formatter, JsonFormatter)
    assert len(ai.handlers) == 1  # the AI file copy
    monkeypatch.setenv("LOG_FORMAT", "text")
    logs.configure()
    assert not isinstance(root.handlers[0].formatter, JsonFormatter)
    ai.handlers[0].close()
