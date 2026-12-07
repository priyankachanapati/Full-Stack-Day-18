"""Day 17 Mini-Project 2 API: similar resolved tickets and knowledge search.

Fake embedder (tests/kb_fakes.py) and an in-memory Chroma collection per test; the real model is
evaluated separately (eval/knowledge)."""

import pytest
from kb_fakes import BrokenEmbedder, memory_knowledge_base
from test_tickets import assert_problem

from ticket_api.knowledge.store import Entry
from ticket_api.main import app, get_knowledge_base
from ticket_api.models import Comment, Ticket


def resolve(client, ticket_id: int, final: str = "resolved") -> None:
    for status in ("in_progress", "resolved", *(("closed",) if final == "closed" else ())):
        response = client.patch(f"/tickets/{ticket_id}/status", json={"status": status})
        assert response.status_code == 200, response.text


@pytest.fixture
def agent(anonymous, people):
    anonymous.headers.update(people["agent"]["headers"])
    return anonymous


@pytest.fixture
def solved(db, people, knowledge, agent):
    """Resolved tickets of two employees, indexed through the normal status route."""
    owner, other = people["owner"]["id"], people["other"]["id"]
    texts = [
        (owner, "VPN disconnects every hour", "Remote VPN drops during video calls"),
        (owner, "Printer jams on floor two", "Paper jam in the printer tray"),
        (other, "VPN keeps dropping at home", "VPN disconnects when Wi-Fi changes"),
        (other, "Outlook asks for password again", "Outlook password prompt loops"),
    ]
    tickets = [Ticket(title=t, description=d, requester_id=r) for r, t, d in texts]
    db.add_all(tickets)
    db.commit()
    for ticket in tickets:
        resolve(agent, ticket.id)
    db.add(
        Comment(
            ticket_id=tickets[0].id, author_id=people["agent"]["id"], body="Updated client to 5.2."
        )
    )
    db.commit()
    assert knowledge.ids() == {t.id for t in tickets}
    return tickets


def ids(response) -> list[int]:
    assert response.status_code == 200, response.text
    return [item["ticket_id"] for item in response.json()["items"]]


def test_search_returns_the_top_3_resolved_tickets_with_scores(agent, solved):
    response = agent.get("/knowledge/search", params={"q": "my vpn disconnects on calls"})
    body = response.json()
    assert ids(response)[0] in (solved[0].id, solved[2].id) and len(body["items"]) == 3
    assert body["model"] == "test-hashing-embedder" and body["query_ticket_id"] is None
    scores = [item["score"] for item in body["items"]]
    assert scores == sorted(scores, reverse=True) and all(0 <= s <= 1 for s in scores)
    first = next(i for i in body["items"] if i["ticket_id"] == solved[0].id)
    assert first["resolution"] == "Updated client to 5.2." and first["status"] == "resolved"
    assert [p.split(";")[0] for p in response.headers["Server-Timing"].split(", ")] == [
        "embed",
        "search",
        "db",
    ]


def test_similar_for_a_new_ticket_excludes_itself_and_open_tickets(agent, db, people, solved):
    new = Ticket(
        title="VPN disconnects all the time",
        description="vpn drops",
        requester_id=people["owner"]["id"],
    )
    db.add(new)
    db.commit()
    response = agent.get(f"/tickets/{new.id}/similar")
    found = ids(response)
    assert new.id not in found and len(found) == 3
    assert found[0] in (solved[0].id, solved[2].id)
    assert response.json()["query_ticket_id"] == new.id


def test_similar_for_a_resolved_ticket_never_returns_the_ticket_itself(agent, solved):
    assert solved[0].id not in ids(agent.get(f"/tickets/{solved[0].id}/similar?limit=10"))


def test_limit_is_respected_and_validated(agent, solved):
    assert len(ids(agent.get("/knowledge/search", params={"q": "vpn", "limit": 1}))) == 1
    assert len(ids(agent.get("/knowledge/search", params={"q": "vpn", "limit": 10}))) == 4
    for bad in (0, 11):
        assert_problem(agent.get("/knowledge/search", params={"q": "vpn", "limit": bad}), 422)


@pytest.mark.parametrize("q", ["", "ab", "x" * 501, "   "])
def test_search_text_is_validated(agent, solved, q):
    assert_problem(agent.get("/knowledge/search", params={"q": q}), 422)


def test_employee_only_gets_own_resolved_tickets(anonymous, people, solved):
    anonymous.headers.update(people["owner"]["headers"])
    found = ids(anonymous.get("/knowledge/search", params={"q": "vpn disconnects", "limit": 10}))
    assert set(found) == {solved[0].id, solved[1].id}  # never Ben's VPN ticket
    assert "home" not in anonymous.get("/knowledge/search", params={"q": "vpn home wifi"}).text


def test_employee_cannot_ask_for_suggestions_on_someone_elses_ticket(anonymous, people, solved):
    anonymous.headers.update(people["owner"]["headers"])
    assert_problem(anonymous.get(f"/tickets/{solved[2].id}/similar"), 403)
    assert_problem(anonymous.get("/tickets/99999/similar"), 404)


def test_reopened_ticket_leaves_the_knowledge_base(agent, knowledge, solved):
    response = agent.patch(f"/tickets/{solved[0].id}/status", json={"status": "in_progress"})
    assert response.status_code == 200
    assert solved[0].id not in knowledge.ids()
    assert solved[0].id not in ids(agent.get("/knowledge/search", params={"q": "vpn calls"}))


def test_stale_index_entry_is_not_shown(agent, db, knowledge, solved):
    """The index still has the ticket, but the database says it is open again: not shown."""
    db.get(Ticket, solved[0].id).status = "open"
    db.commit()
    assert solved[0].id in knowledge.ids()
    assert solved[0].id not in ids(
        agent.get("/knowledge/search", params={"q": "vpn calls", "limit": 10})
    )


def test_closing_and_editing_keep_the_index_current(agent, db, knowledge, people):
    ticket = Ticket(
        title="Keyboard keys stick", description="x", requester_id=people["owner"]["id"]
    )
    db.add(ticket)
    db.commit()
    resolve(agent, ticket.id, final="closed")
    assert ticket.id in knowledge.ids()
    agent.patch(f"/tickets/{ticket.id}", json={"title": "Docking station has no power"})
    stored = knowledge.collection.get(ids=[str(ticket.id)], include=["documents", "metadatas"])
    assert stored["documents"][0].startswith("Docking station")
    assert stored["metadatas"][0]["status"] == "closed"


def test_reindex_rebuilds_from_the_database(agent, db, knowledge, solved):
    knowledge.remove([solved[1].id])  # lost entry
    knowledge.upsert([Entry(999, "ghost", "", 1, "resolved", "other")])  # deleted ticket
    response = agent.post("/knowledge/reindex")
    assert response.status_code == 200
    assert response.json() == {"indexed": 4, "removed": 1, "model": "test-hashing-embedder"}
    assert knowledge.ids() == {t.id for t in solved}


def test_unavailable_knowledge_base_is_503_and_status_changes_still_work(agent, db, people):
    app.dependency_overrides[get_knowledge_base] = lambda: None
    response = agent.get("/knowledge/search", params={"q": "vpn drops"})
    problem = assert_problem(response, 503)
    assert (
        problem["type"].endswith("knowledge-unavailable")
        and response.headers["Retry-After"] == "30"
    )
    ticket = Ticket(title="Mouse broken", description="x", requester_id=people["owner"]["id"])
    db.add(ticket)
    db.commit()
    assert (
        agent.patch(f"/tickets/{ticket.id}/status", json={"status": "in_progress"}).status_code
        == 200
    )


def test_model_failure_is_503_without_details(agent, solved):
    app.dependency_overrides[get_knowledge_base] = lambda: memory_knowledge_base(BrokenEmbedder())
    response = agent.get(f"/tickets/{solved[0].id}/similar")
    assert_problem(response, 503)
    assert "model files" not in response.text


def test_index_failure_does_not_undo_the_status_change(agent, db, people):
    app.dependency_overrides[get_knowledge_base] = lambda: memory_knowledge_base(BrokenEmbedder())
    ticket = Ticket(title="Laptop fan loud", description="x", requester_id=people["owner"]["id"])
    db.add(ticket)
    db.commit()
    resolve(agent, ticket.id)
    db.refresh(ticket)
    assert ticket.status == "resolved"


def test_search_needs_sign_in(anonymous, solved):
    anonymous.headers.pop("Authorization")  # `solved` signed the shared client in as the agent
    assert_problem(anonymous.get("/knowledge/search", params={"q": "vpn"}), 401)
