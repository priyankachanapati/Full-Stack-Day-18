import os
from collections.abc import AsyncIterator, Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


def normalise_url(url: str) -> str:
    """Day 18: postgres:// and postgresql:// use psycopg 3, which has a sync and an asyncio mode."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


DATABASE_URL = normalise_url(os.getenv("DATABASE_URL") or "sqlite:///./ticket_api.db")
PG_CONNECT_TIMEOUT = {"connect_timeout": 3}  # seconds; a dead database fails the health check fast


class Base(DeclarativeBase):
    pass


def _foreign_keys_on(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def make_engine(url: str) -> Engine:
    url = normalise_url(url)
    sqlite = url.startswith("sqlite")
    engine = create_engine(
        url,
        connect_args={"check_same_thread": False} if sqlite else PG_CONNECT_TIMEOUT,
        pool_pre_ping=not sqlite,
    )
    if sqlite:
        _foreign_keys_on(engine)
    return engine


def async_url(url: str) -> str:
    """The same database through an asyncio driver (sqlite -> aiosqlite)."""
    if url.startswith("sqlite:"):
        return "sqlite+aiosqlite:" + url.removeprefix("sqlite:")
    return url


def make_async_engine(url: str, **options) -> AsyncEngine:
    """Day 17: asyncio engine. Requests that only wait on the database no longer hold a worker
    thread."""
    url = async_url(normalise_url(url))
    if not url.startswith("sqlite"):
        options = {"connect_args": PG_CONNECT_TIMEOUT, "pool_pre_ping": True, **options}
    engine = create_async_engine(url, **options)
    if engine.dialect.name == "sqlite":
        _foreign_keys_on(engine.sync_engine)
    return engine


engine = make_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
async_engine = make_async_engine(DATABASE_URL)
AsyncSessionLocal = async_sessionmaker(async_engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """Synchronous session: the AI triage and agent routes (their modules use the sync ORM API)."""
    with SessionLocal() as session:
        yield session


async def get_async_session() -> AsyncIterator[AsyncSession]:
    """Asynchronous session: authentication, tickets, comments, dashboard and knowledge routes."""
    async with AsyncSessionLocal() as session:
        yield session
