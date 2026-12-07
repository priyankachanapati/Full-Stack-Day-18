"""Day 17 performance changes: same answers as before, far fewer SQL statements.

Measured latency before/after: 03-Evidence/50-performance (perf/load_test.sh)."""

import random
from datetime import UTC, datetime, timedelta

import pytest
from conftest import add_user
from sqlalchemy import event

from ticket_api import sla
from ticket_api.main import app, get_now
from ticket_api.models import Comment, Ticket

NOW = datetime(2026, 12, 9, 15, 30, tzinfo=UTC)  # a Wednesday


class Statements:
    def __init__(self, engine) -> None:
        self.count = 0
        event.listen(engine.sync_engine, "before_cursor_execute", self._seen)

    def _seen(self, *_args) -> None:
        self.count += 1


@pytest.fixture
def busy(db, people):
    """30 tickets from 30 different employees, and 25 comments by 25 different authors on one."""
    owners = [add_user(db, f"Person{i}", "employee")["id"] for i in range(30)]
    tickets = [
        Ticket(title=f"Ticket {i}", description="x", requester_id=o) for i, o in enumerate(owners)
    ]
    db.add_all(tickets)
    db.commit()
    db.add_all(Comment(ticket_id=tickets[0].id, author_id=o, body="note") for o in owners[:25])
    db.commit()
    return tickets


def test_ticket_list_no_longer_loads_each_requester_separately(anonymous, people, busy):
    statements = Statements(anonymous.async_engine)
    response = anonymous.get("/tickets?limit=30", headers=people["agent"]["headers"])
    assert response.status_code == 200
    assert len({t["requester_name"] for t in response.json()["items"]}) == 30
    # user (sign-in) + count + page + one IN query for all requesters; before Day 17: 3 + 30
    assert statements.count == 4


def test_comment_list_no_longer_loads_each_author_separately(anonymous, people, busy):
    statements = Statements(anonymous.async_engine)
    response = anonymous.get(f"/tickets/{busy[0].id}/comments", headers=people["agent"]["headers"])
    assert response.status_code == 200
    assert len({c["author_name"] for c in response.json()}) == 25
    # user + ticket (with requester) + comments + one IN query for the authors; before: 3 + 25
    assert statements.count <= 5


def random_tickets(rng: random.Random, owner: int, count: int) -> list[Ticket]:
    return [
        Ticket(
            title=f"T{i}",
            description="x",
            status=rng.choice(sla.STATUSES),
            priority=rng.choice(list(sla.SLA_HOURS)),
            requester_id=owner,
            created_at=NOW - timedelta(minutes=rng.randrange(0, 60 * 24 * 14)),
        )
        for i in range(count)
    ]


def test_dashboard_in_sql_gives_exactly_the_old_python_result(anonymous, db, people):
    rng = random.Random(17)
    tickets = random_tickets(rng, people["owner"]["id"], 600)
    db.add_all(tickets)
    db.commit()
    app.dependency_overrides[get_now] = lambda: NOW
    response = anonymous.get("/dashboard", headers=people["agent"]["headers"])
    expected = sla.summarise([(t.status, t.priority, t.created_at) for t in tickets], NOW)
    assert response.status_code == 200
    body = response.json()
    assert {k: body[k] for k in expected} == expected
    assert 0 < expected["overdue"] < expected["total"]


def test_overdue_windows_bound_every_due_date():
    """The SQL shortcut is only safe if certain_before/possible_before really bound due_at()."""
    rng = random.Random(9)
    for _ in range(3000):
        created = NOW - timedelta(minutes=rng.randrange(0, 60 * 24 * 21))
        priority = rng.choice(list(sla.SLA_HOURS))
        certain, possible = sla.overdue_windows(NOW)[priority]
        overdue = sla.is_overdue("open", priority, created, NOW)
        if created < certain:
            assert overdue, (priority, created)
        if created >= possible:
            assert not overdue, (priority, created)
