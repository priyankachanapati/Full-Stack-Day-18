"""Day 17: counts the SQL statements one request runs (finds N+1 patterns).

Usage (see load_test.sh):
    DATABASE_URL=sqlite:///<tmp>/perf.db JWT_SECRET=... python perf/count_queries.py <ticket_id>
"""

import sys

from fastapi.testclient import TestClient
from sqlalchemy import event, select

from ticket_api import database, security
from ticket_api.main import app
from ticket_api.models import User

statements: list[str] = []


def count(*args) -> None:
    statements.append(str(args[2]).split()[0])  # the SQL verb


def engines():
    yield database.engine
    async_engine = getattr(database, "async_engine", None)  # after the Day 17 async change
    if async_engine is not None:
        yield async_engine.sync_engine


for engine in engines():
    event.listen(engine, "before_cursor_execute", count)

with database.SessionLocal() as db:
    agent = db.scalar(select(User).where(User.email == "perf-agent@example.com"))
headers = {"Authorization": f"Bearer {security.create_token(agent.id)}"}
ticket_id = sys.argv[1]
with TestClient(app) as client:
    for path in ("/tickets?limit=100", f"/tickets/{ticket_id}/comments", "/dashboard"):
        statements.clear()
        response = client.get(path, headers=headers)
        assert response.status_code == 200, response.text
        print(f"GET {path:28} -> {response.status_code}, {len(statements)} SQL statements")
