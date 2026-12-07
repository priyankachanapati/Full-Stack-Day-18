"""Day 17 debugging lab: regression tests for the two root causes found with the debuggers.

1. VS Code (conditional breakpoint `status not in counts` in sla.summarise): a status spelled
differently from
   the ticket model ('in-progress' instead of 'in_progress') made GET /dashboard fail with KeyError
   -> 500.
2. Chrome DevTools (Network + Console): that 500 had no CORS header, so the browser showed a CORS
error and the
   page said "Cannot reach the server" instead of a server error.
"""

import importlib
from typing import get_args

from fastapi.testclient import TestClient

import ticket_api.main as main_module
from ticket_api import schemas, sla
from ticket_api.main import app

ORIGIN = "http://localhost:5173"


def test_sla_statuses_are_exactly_the_ticket_statuses():
    assert sla.STATUSES == get_args(schemas.Status)


def test_dashboard_counts_an_in_progress_ticket(client, make_ticket):
    ticket = make_ticket()
    client.patch(f"/tickets/{ticket['id']}/status", json={"status": "in_progress"})
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert response.json()["in_progress"] == 1


def test_a_500_still_carries_the_cors_header(monkeypatch, client):
    """An unexpected error must reach the page as a readable 500 Problem, not as a CORS failure."""
    monkeypatch.setenv("CORS_ORIGINS", ORIGIN)

    def broken_clock():
        raise RuntimeError("boom")

    fresh = importlib.reload(main_module).app  # CORS is configured when the app module is imported
    try:
        fresh.dependency_overrides.update(app.dependency_overrides)
        fresh.dependency_overrides[main_module.get_now] = broken_clock
        with TestClient(fresh, raise_server_exceptions=False) as browser:
            response = browser.get("/dashboard", headers={**client.headers, "Origin": ORIGIN})
        assert response.status_code == 500
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert response.headers["content-type"] == "application/problem+json"
        assert "boom" not in response.text
    finally:
        monkeypatch.delenv("CORS_ORIGINS")
        importlib.reload(main_module)  # back to the app without CORS
