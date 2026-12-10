import ipaddress
import secrets
import socket
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from ai_fakes import FakeProvider
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from kb_fakes import memory_knowledge_base
from sqlalchemy import create_engine, event
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from ticket_api import security
from ticket_api.database import (
    Base,
    get_async_session,
    get_session,
    make_async_engine,
    make_engine,
)
from ticket_api.dependencies import get_usage_recorder
from ticket_api.knowledge.store import KnowledgeBase
from ticket_api.main import app, get_agent_client, get_knowledge_base, get_provider
from ticket_api.models import User
from ticket_api.observability.llm import UsageRecorder

ROOT = Path(__file__).parents[1]


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET", secrets.token_urlsafe(48))
    monkeypatch.delenv("ACCESS_TOKEN_MINUTES", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)  # tests never reach a real provider
    monkeypatch.setenv("AI_MAX_RETRIES", "2")


class NetworkBlocked(OSError):
    """Raised when a test tries to reach a host outside this machine."""


def _is_local(host: object) -> bool:
    if not isinstance(host, str):  # e.g. AF_UNIX paths
        return True
    if host in ("localhost", ""):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def no_external_network(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Day 16: no test may reach a real model provider or any other outside host. Name lookups
    and connections to anything but loopback fail and are recorded, so a test can prove it."""
    attempts: list[str] = []
    real_getaddrinfo, real_connect = socket.getaddrinfo, socket.socket.connect

    def guarded_getaddrinfo(host, *args, **kwargs):
        if not _is_local(host.decode() if isinstance(host, bytes) else host):
            attempts.append(f"lookup {host}")
            raise NetworkBlocked(f"tests must not resolve {host}")
        return real_getaddrinfo(host, *args, **kwargs)

    def guarded_connect(sock, address):
        host = address[0] if isinstance(address, tuple) else address
        if not _is_local(host):
            attempts.append(f"connect {host}")
            raise NetworkBlocked(f"tests must not connect to {host}")
        return real_connect(sock, address)

    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    return attempts


@pytest.fixture
def memory_engine():
    """Day 16: an in-memory SQLite database for one test. StaticPool keeps the single connection
    alive across sessions (otherwise the database would disappear). The schema comes from the
    models; the migrations are tested separately on a file (see `db`).
    Day 17: a named, shared-cache in-memory database, so the API's async sessions (aiosqlite) can
    open the same database; it still lives only in memory and only for this test."""
    name = f"memdb_{uuid.uuid4().hex}"
    engine = create_engine(
        f"sqlite:///file:{name}?mode=memory&cache=shared&uri=true",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _foreign_keys(connection, _record) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def memory_db(memory_engine) -> Iterator[Session]:
    with sessionmaker(bind=memory_engine)() as session:
        yield session


def use_database(url: str):
    """Day 17: points the API's async sessions at the test database (NullPool: a connection per
    session, nothing left open between tests)."""
    engine = make_async_engine(url, poolclass=NullPool)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_async_session] = override
    return engine


@pytest.fixture
def knowledge() -> KnowledgeBase:
    """Day 17: an empty in-memory vector store with the deterministic test embedder."""
    return memory_knowledge_base()


@pytest.fixture
def memory_client(memory_engine, provider, knowledge) -> Iterator[TestClient]:
    """The API on the in-memory database; every request gets its own session."""
    factory = sessionmaker(bind=memory_engine)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    use_database(str(memory_engine.url))
    app.dependency_overrides[get_usage_recorder] = lambda: UsageRecorder(factory)  # Day 18
    app.dependency_overrides[get_knowledge_base] = lambda: knowledge
    app.dependency_overrides[get_provider] = lambda: provider
    app.dependency_overrides[get_agent_client] = lambda: None
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def provider() -> FakeProvider:
    return FakeProvider()


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Session]:
    """A real SQLite file created by the migrations, separate from the development database."""
    url = f"sqlite:///{tmp_path}/test.db"
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    engine = make_engine(url)
    with sessionmaker(bind=engine)() as session:
        yield session
    engine.dispose()


@pytest.fixture
def anonymous(db: Session, provider: FakeProvider, knowledge) -> Iterator[TestClient]:
    factory = sessionmaker(bind=db.get_bind())

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override
    engine = use_database(db.get_bind().url.render_as_string(hide_password=False))
    app.dependency_overrides[get_usage_recorder] = lambda: UsageRecorder(factory)  # Day 18
    app.dependency_overrides[get_knowledge_base] = lambda: knowledge
    app.dependency_overrides[get_provider] = lambda: provider
    app.dependency_overrides[get_agent_client] = lambda: None  # agent tests set their own model
    with TestClient(app, raise_server_exceptions=False) as test_client:
        test_client.async_engine = engine  # Day 17: tests can count the API's SQL statements
        yield test_client
    app.dependency_overrides.clear()


PASSWORD = "correct-horse-battery"


def add_user(db: Session, name: str, role: str) -> dict:
    """Creates a user and returns the id with an Authorization header for it."""
    user = User(
        name=name,
        email=f"{name.lower()}@example.com",
        role=role,
        password_hash=security.hasher.hash(PASSWORD),
    )
    db.add(user)
    db.commit()
    return {"id": user.id, "headers": {"Authorization": f"Bearer {security.create_token(user.id)}"}}


@pytest.fixture
def people(db: Session) -> dict[str, dict]:
    return {
        "owner": add_user(db, "Asha", "employee"),
        "other": add_user(db, "Ben", "employee"),
        "agent": add_user(db, "Chen", "agent"),
    }


@pytest.fixture
def client(anonymous: TestClient, people) -> TestClient:
    """Signed in as the employee who owns the tickets made in the test."""
    anonymous.headers.update(people["owner"]["headers"])
    return anonymous


@pytest.fixture
def user_id(people) -> int:
    return people["owner"]["id"]


@pytest.fixture
def make_ticket(client: TestClient):
    def make(**changes) -> dict:
        body = {"title": "Laptop", "description": "Will not start"}
        response = client.post("/tickets", json=body | changes)
        assert response.status_code == 201, response.text
        return response.json()

    return make
