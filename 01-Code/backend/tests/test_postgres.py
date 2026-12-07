"""Day 18: the same migrations and API on PostgreSQL (the database used by Docker Compose).

Runs only when TEST_POSTGRES_URL points at an EMPTY throwaway database (CI starts a postgres
service; locally:
see the runbook). Everything in it is dropped at the end.
"""

import os
import time
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from conftest import PASSWORD, ROOT, use_database
from fastapi.testclient import TestClient
from kb_fakes import memory_knowledge_base
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session, sessionmaker

from ticket_api.database import get_session, make_engine
from ticket_api.dependencies import get_usage_recorder
from ticket_api.main import app, get_agent_client, get_knowledge_base, get_provider
from ticket_api.models import LlmUsage
from ticket_api.observability.llm import UsageRecorder

URL = os.getenv("TEST_POSTGRES_URL", "")
# CI sets REQUIRE_POSTGRES=1: there a missing URL is a failure, never a silent skip.
pytestmark = pytest.mark.skipif(
    not URL and os.getenv("REQUIRE_POSTGRES") != "1", reason="TEST_POSTGRES_URL is not set"
)
TABLES = {"users", "tickets", "comments", "ai_triage_log", "agent_actions", "agent_tool_calls"}


def alembic_config() -> Config:
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", URL.replace("%", "%%"))
    return config


@pytest.fixture
def pg() -> Iterator[Session]:
    config = alembic_config()
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    engine = make_engine(URL)
    with sessionmaker(bind=engine)() as session:
        yield session
    engine.dispose()
    command.downgrade(config, "base")


@pytest.fixture
def pg_client(pg: Session, provider) -> Iterator[TestClient]:
    factory = sessionmaker(bind=pg.get_bind())

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    use_database(URL)
    app.dependency_overrides[get_usage_recorder] = lambda: UsageRecorder(factory)
    app.dependency_overrides[get_knowledge_base] = memory_knowledge_base
    app.dependency_overrides[get_provider] = lambda: provider
    app.dependency_overrides[get_agent_client] = lambda: None
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
    app.dependency_overrides.clear()


def test_migrations_go_up_down_and_up_again_on_postgres(pg):
    names = set(inspect(pg.get_bind()).get_table_names())
    assert TABLES | {"llm_usage", "alembic_version"} <= names
    config = alembic_config()
    command.downgrade(config, "d7e3f1a2b4c5")
    assert "llm_usage" not in inspect(make_engine(URL)).get_table_names()
    command.upgrade(config, "head")


def test_health_and_a_ticket_round_trip_on_postgres(pg_client):
    assert pg_client.get("/health").json() == {"status": "ok", "checks": {"database": "ok"}}
    user = {"name": "Asha", "email": "asha@example.com", "password": PASSWORD}
    assert pg_client.post("/users", json=user).status_code == 201
    token = pg_client.post("/token", data={"username": user["email"], "password": PASSWORD}).json()[
        "access_token"
    ]
    headers = {"Authorization": f"Bearer {token}"}
    created = pg_client.post(
        "/tickets", json={"title": "VPN drops", "description": "Every hour"}, headers=headers
    )
    assert created.status_code == 201, created.text
    page = pg_client.get("/tickets", headers=headers).json()
    assert [t["title"] for t in page["items"]] == ["VPN drops"]
    assert pg_client.get("/dashboard", headers=headers).status_code == 200


def test_daily_usage_report_runs_on_postgres(pg_client, pg, people_pg):
    pg.add_all(
        LlmUsage(
            created_at=datetime(2026, 12, 7, hour, tzinfo=UTC),
            operation="triage",
            provider="groq",
            model="openai/gpt-oss-20b",
            status="ok",
            input_tokens=1000,
            output_tokens=500,
            latency_ms=700,
            estimated_cost_usd=0.00035,
        )
        for hour in (9, 10)
    )
    pg.commit()
    report = pg_client.get("/ops/llm-usage?days=90", headers=people_pg).json()
    [row] = report["rows"]
    assert (row["day"], row["requests"], row["input_tokens"]) == ("2026-12-07", 2, 2000)
    assert row["estimated_cost_usd"] == pytest.approx(0.0007)


@pytest.fixture
def people_pg(pg) -> dict:
    """An agent's Authorization header on the Postgres database."""
    from conftest import add_user

    return add_user(pg, "Agent", "agent")["headers"]


def test_dashboard_reader_may_read_llm_usage_and_nothing_else(pg):
    """The Grafana role gets SELECT on llm_usage only (granted by the migration when the role
    exists)."""
    pg.execute(
        text(
            "DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='grafana_reader') "
            "THEN CREATE ROLE grafana_reader NOLOGIN; END IF; END $$;"
        )
    )
    pg.commit()
    config = alembic_config()
    command.downgrade(config, "d7e3f1a2b4c5")
    command.upgrade(config, "head")

    def allowed(table: str) -> bool:
        query = text("SELECT has_table_privilege('grafana_reader', :t, 'SELECT')")
        return pg.execute(query, {"t": table}).scalar()

    assert allowed("llm_usage") is True
    assert not any(allowed(table) for table in TABLES)


def test_health_is_503_quickly_when_postgres_is_unreachable(pg_client):
    use_database("postgresql+psycopg://nobody:nothing@127.0.0.1:1/none")
    started = time.perf_counter()
    response = pg_client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "checks": {"database": "unreachable"}}
    assert "nobody" not in response.text and "127.0.0.1" not in response.text
    assert time.perf_counter() - started < 5
