"""Day 16 Activity 1: ticket CRUD integration tests with TestClient on an in-memory SQLite database.

Every test gets a new in-memory database (`memory_engine`), so nothing leaks between tests and no
file or development database is touched. Assertions check the response AND what was stored.
"""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from conftest import add_user
from sqlalchemy import inspect

from ticket_api import database, security
from ticket_api.models import Comment, Ticket


@pytest.fixture
def users(memory_db) -> dict[str, dict]:
    return {
        "owner": add_user(memory_db, "Asha", "employee"),
        "other": add_user(memory_db, "Ben", "employee"),
        "agent": add_user(memory_db, "Chen", "agent"),
    }


@pytest.fixture
def as_owner(memory_client, users):
    memory_client.headers.update(users["owner"]["headers"])
    return memory_client


def stored(memory_db, ticket_id: int) -> Ticket | None:
    memory_db.expire_all()  # read what the API committed, not a cached object
    return memory_db.get(Ticket, ticket_id)


def create(client, **changes) -> dict:
    body = {"title": "Laptop does not start", "description": "Power light blinks twice."}
    response = client.post("/tickets", json=body | changes)
    assert response.status_code == 201, response.text
    return response.json()


# --- the test database itself -----------------------------------------------------------------


def test_memory_database_is_separate_from_the_application_database(memory_engine):
    # in memory: no file at all (Day 17: a named shared-cache memory database, see conftest.py)
    assert memory_engine.url.database.startswith("file:memdb_")
    assert memory_engine.url.query == {"mode": "memory", "cache": "shared", "uri": "true"}
    assert memory_engine.url != database.engine.url
    assert {"users", "tickets", "comments", "agent_actions"} <= set(
        inspect(memory_engine).get_table_names()
    )


@pytest.mark.parametrize("run", ["first", "second"])
def test_each_test_starts_with_an_empty_database(memory_db, run):
    """Runs twice; each run writes a ticket. If data leaked, the second run would see one."""
    assert memory_db.query(Ticket).count() == 0
    owner = add_user(memory_db, f"User {run}", "employee")
    memory_db.add(Ticket(title=f"Ticket {run}", description="x", requester_id=owner["id"]))
    memory_db.commit()
    assert memory_db.query(Ticket).count() == 1


def test_foreign_keys_are_enforced_in_the_memory_database(memory_db):
    from sqlalchemy.exc import IntegrityError

    memory_db.add(Ticket(title="Orphan", description="x", requester_id=999))
    with pytest.raises(IntegrityError):
        memory_db.commit()


# --- create, read, list, update, close ----------------------------------------------------------


def test_full_ticket_lifecycle_is_persisted(as_owner, memory_db, users):
    ticket = create(as_owner, priority="high", category="hardware")
    row = stored(memory_db, ticket["id"])
    assert (row.title, row.status, row.priority, row.category) == (
        "Laptop does not start",
        "open",
        "high",
        "hardware",
    )
    assert row.requester_id == users["owner"]["id"]

    read = as_owner.get(f"/tickets/{ticket['id']}").json()
    assert read == ticket  # reading returns exactly what was created

    listed = as_owner.get("/tickets").json()
    assert (listed["total"], [t["id"] for t in listed["items"]]) == (1, [ticket["id"]])

    updated = as_owner.patch(f"/tickets/{ticket['id']}", json={"priority": "low"}).json()
    assert updated["priority"] == "low" and updated["title"] == ticket["title"]
    assert stored(memory_db, ticket["id"]).priority == "low"

    for status in ("in_progress", "resolved", "closed"):
        response = as_owner.patch(f"/tickets/{ticket['id']}/status", json={"status": status})
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
        assert stored(memory_db, ticket["id"]).status == status
    assert response.json()["allowed_transitions"] == []  # closed is final


def test_comment_is_stored_with_the_signed_in_author(as_owner, memory_db, users):
    ticket = create(as_owner)
    response = as_owner.post(f"/tickets/{ticket['id']}/comments", json={"body": "Any news?"})
    assert response.status_code == 201
    memory_db.expire_all()
    [comment] = memory_db.query(Comment).all()
    assert (comment.ticket_id, comment.author_id, comment.body) == (
        ticket["id"],
        users["owner"]["id"],
        "Any news?",
    )


@pytest.mark.parametrize(
    ("start", "target"),
    [("open", "resolved"), ("in_progress", "closed"), ("closed", "open")],
)
def test_status_changes_outside_the_workflow_are_409_and_not_stored(
    as_owner, memory_db, start, target
):
    ticket = create(as_owner)
    row = stored(memory_db, ticket["id"])
    row.status = start
    memory_db.commit()
    response = as_owner.patch(f"/tickets/{ticket['id']}/status", json={"status": target})
    assert response.status_code == 409
    assert response.json()["detail"] == f"Status cannot change from {start} to {target}."
    assert stored(memory_db, ticket["id"]).status == start


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/tickets/{id}", None),
        ("PATCH", "/tickets/{id}", {"priority": "low"}),
        ("PATCH", "/tickets/{id}/status", {"status": "closed"}),
        ("POST", "/tickets/{id}/comments", {"body": "Hello"}),
    ],
)
def test_missing_ticket_is_404_and_nothing_is_written(as_owner, memory_db, method, path, body):
    response = as_owner.request(method, path.format(id=4242), json=body)
    assert response.status_code == 404
    assert response.json()["detail"] == "Ticket 4242 was not found."
    assert memory_db.query(Ticket).count() == 0 and memory_db.query(Comment).count() == 0


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"title": "ab"}, "title"),  # shorter than 3 characters
        ({"title": "x" * 101}, "title"),
        ({"priority": "urgent"}, "priority"),
        ({"status": "closed"}, "status"),  # status changes only through /status
        ({"requester_id": 2}, "requester_id"),  # unknown fields are refused
    ],
)
def test_invalid_update_is_422_and_the_ticket_is_unchanged(as_owner, memory_db, body, field):
    ticket = create(as_owner)
    response = as_owner.patch(f"/tickets/{ticket['id']}", json=body)
    assert response.status_code == 422
    assert field in {e["field"] for e in response.json()["errors"]}
    row = stored(memory_db, ticket["id"])
    assert (row.title, row.priority, row.status) == (ticket["title"], "medium", "open")


# --- authentication (401) and authorization (403) ----------------------------------------------


def expired_token(user_id: int) -> str:
    then = datetime.now(UTC) - timedelta(hours=2)
    return security.create_token(user_id, now=then)


@pytest.mark.parametrize(
    "auth",
    [None, "Bearer not-a-token", "Basic YXNoYTpzZWNyZXQ=", "expired"],
)
def test_requests_without_a_valid_token_are_401(memory_client, memory_db, users, auth):
    if auth == "expired":
        auth = f"Bearer {expired_token(users['owner']['id'])}"
    headers = {"Authorization": auth} if auth else {}
    response = memory_client.post(
        "/tickets", json={"title": "Mouse broken", "description": "x"}, headers=headers
    )
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert memory_db.query(Ticket).count() == 0


def test_forged_admin_token_is_401(memory_client, users):
    forged = jwt.encode({"sub": "1", "role": "admin"}, "x" * 48, algorithm="HS256")
    response = memory_client.get("/users", headers={"Authorization": f"Bearer {forged}"})
    assert response.status_code == 401


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/tickets/{id}", None),
        ("PATCH", "/tickets/{id}", {"priority": "low"}),
        ("PATCH", "/tickets/{id}/status", {"status": "closed"}),
        ("POST", "/tickets/{id}/comments", {"body": "Mine now"}),
    ],
)
def test_other_employee_gets_403_and_cannot_change_the_ticket(
    memory_client, memory_db, users, method, path, body
):
    owner_headers, other_headers = users["owner"]["headers"], users["other"]["headers"]
    created = memory_client.post(
        "/tickets", json={"title": "Laptop", "description": "x"}, headers=owner_headers
    ).json()
    response = memory_client.request(
        method, path.format(id=created["id"]), json=body, headers=other_headers
    )
    assert response.status_code == 403
    assert "Laptop" not in response.text
    row = stored(memory_db, created["id"])
    assert (row.priority, row.status) == ("medium", "open")
    assert memory_db.query(Comment).count() == 0


def test_other_employee_does_not_see_the_ticket_in_lists(memory_client, users):
    memory_client.post(
        "/tickets",
        json={"title": "Private laptop", "description": "x"},
        headers=users["owner"]["headers"],
    )
    theirs = memory_client.get("/tickets", headers=users["other"]["headers"]).json()
    assert theirs["total"] == 0 and theirs["items"] == []
    agents = memory_client.get("/tickets", headers=users["agent"]["headers"]).json()
    assert [t["title"] for t in agents["items"]] == ["Private laptop"]


@pytest.mark.parametrize(
    ("who", "path", "expected"),
    [
        ("owner", "/users", 403),  # only agents list users
        ("owner", "/triage-log", 403),
        ("agent", "/users", 200),
        ("agent", "/triage-log", 200),
    ],
)
def test_agent_only_endpoints(memory_client, users, who, path, expected):
    response = memory_client.get(path, headers=users[who]["headers"])
    assert response.status_code == expected


def test_agent_can_close_an_employees_ticket(memory_client, memory_db, users):
    created = memory_client.post(
        "/tickets", json={"title": "Laptop", "description": "x"}, headers=users["owner"]["headers"]
    ).json()
    response = memory_client.patch(
        f"/tickets/{created['id']}/status",
        json={"status": "closed"},
        headers=users["agent"]["headers"],
    )
    assert response.status_code == 200
    assert stored(memory_db, created["id"]).status == "closed"
