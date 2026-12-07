"""Day 17 Mini-Project 2: suggest similar resolved tickets (embeddings + ChromaDB).

Flow: embed the text (local MiniLM model) -> nearest resolved/closed tickets in ChromaDB
(employees: only their own) -> load those tickets from the database again with the normal
visibility rule, so a stale index entry can never show a ticket that is gone, reopened or not
visible -> top N with the similarity score. CPU-bound work (embedding, vector search) runs in a
worker thread; the database part is async. Each response has a Server-Timing header (embed, search,
db) for profiling in the browser's Network panel.
"""

import time
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from ticket_api import errors, models, schemas, security
from ticket_api.dependencies import TICKET_ERRORS, AsyncAccessibleTicket, AsyncDb, Knowledge
from ticket_api.knowledge.store import RESOLVED_STATUSES, Entry, KnowledgeBase, document
from ticket_api.security import AsyncCurrentUser, visible_to

router = APIRouter(tags=["knowledge"])
Limit = Annotated[int, Query(ge=1, le=10, description="How many suggestions (default 3)")]
UNAVAILABLE = "The knowledge base is not available right now. Try again later."
RESOLUTION_LENGTH = 280


def unavailable() -> errors.ApiError:
    error = errors.ApiError(503, "knowledge-unavailable", "Knowledge base unavailable", UNAVAILABLE)
    error.headers = {"Retry-After": "30"}
    return error


def _available(knowledge: KnowledgeBase | None) -> KnowledgeBase:
    if knowledge is None:
        raise unavailable()
    return knowledge


async def _suggest(
    text: str,
    db: AsyncDb,
    user: models.User,
    knowledge: KnowledgeBase,
    limit: int,
    response: Response,
    exclude_id: int | None = None,
) -> list[schemas.SimilarTicket]:
    started = time.perf_counter()
    try:
        vector = await run_in_threadpool(knowledge.embed_query, text)
        embedded = time.perf_counter()
        owner = None if user.role == "agent" else user.id  # employees: only their own tickets
        matches = await run_in_threadpool(knowledge.nearest, vector, limit, owner, exclude_id)
    except Exception as exc:
        raise unavailable() from exc
    searched = time.perf_counter()

    ids = [m.ticket_id for m in matches]
    query = select(models.Ticket).where(
        models.Ticket.id.in_(ids), models.Ticket.status.in_(RESOLVED_STATUSES)
    )
    tickets = {t.id: t for t in await db.scalars(visible_to(query, user))}
    notes = await db.execute(
        select(models.Comment.ticket_id, models.Comment.body)
        .join(models.User, models.Comment.author_id == models.User.id)
        .where(models.Comment.ticket_id.in_(ids), models.User.role == "agent")
        .order_by(models.Comment.id)
    )
    resolution = {ticket_id: body for ticket_id, body in notes}  # the latest agent comment wins
    done = time.perf_counter()

    response.headers["Server-Timing"] = ", ".join(
        f"{name};dur={(end - start) * 1000:.1f}"
        for name, start, end in (
            ("embed", started, embedded),
            ("search", embedded, searched),
            ("db", searched, done),
        )
    )
    return [
        schemas.SimilarTicket(
            ticket_id=m.ticket_id,
            title=tickets[m.ticket_id].title,
            status=tickets[m.ticket_id].status,
            priority=tickets[m.ticket_id].priority,
            category=tickets[m.ticket_id].category,
            score=max(0.0, min(1.0, m.score)),
            resolution=(resolution.get(m.ticket_id) or "")[:RESOLUTION_LENGTH] or None,
        )
        for m in matches
        if m.ticket_id in tickets
    ]


@router.get("/tickets/{ticket_id}/similar", responses=errors.responses(*TICKET_ERRORS, 503))
async def similar_tickets(
    ticket: AsyncAccessibleTicket,
    db: AsyncDb,
    user: AsyncCurrentUser,
    knowledge: Knowledge,
    response: Response,
    limit: Limit = 3,
) -> schemas.SimilarTickets:
    """Resolved or closed tickets most similar to this one (never the ticket itself)."""
    kb = _available(knowledge)
    text = document(ticket.title, ticket.description)
    items = await _suggest(text, db, user, kb, limit, response, exclude_id=ticket.id)
    return schemas.SimilarTickets(query_ticket_id=ticket.id, model=kb.model, items=items)


@router.get("/knowledge/search", responses=errors.responses(401, 422, 503))
async def search_knowledge(
    q: Annotated[str, Query(min_length=3, max_length=500, description="Problem description")],
    db: AsyncDb,
    user: AsyncCurrentUser,
    knowledge: Knowledge,
    response: Response,
    limit: Limit = 3,
) -> schemas.SimilarTickets:
    """Free-text search over resolved and closed tickets."""
    kb = _available(knowledge)
    if not q.strip():
        raise errors.ApiError(422, "validation", "Validation error", "Describe the problem.")
    items = await _suggest(q.strip(), db, user, kb, limit, response)
    return schemas.SimilarTickets(model=kb.model, items=items)


@router.post(
    "/knowledge/reindex",
    dependencies=[Depends(security.require_agent_async)],
    responses=errors.responses(401, 403, 503),
)
async def reindex(db: AsyncDb, knowledge: Knowledge) -> schemas.KnowledgeReindex:
    """Rebuilds the index from the database: every resolved or closed ticket, nothing else."""
    kb = _available(knowledge)
    rows = (
        await db.scalars(select(models.Ticket).where(models.Ticket.status.in_(RESOLVED_STATUSES)))
    ).all()
    entries = [
        Entry(t.id, t.title, t.description, t.requester_id, t.status, t.category) for t in rows
    ]
    try:
        stale = sorted(await run_in_threadpool(kb.ids) - {e.ticket_id for e in entries})
        await run_in_threadpool(kb.remove, stale)
        indexed = await run_in_threadpool(kb.upsert, entries)
    except Exception as exc:
        raise unavailable() from exc
    return schemas.KnowledgeReindex(indexed=indexed, removed=len(stale), model=kb.model)
