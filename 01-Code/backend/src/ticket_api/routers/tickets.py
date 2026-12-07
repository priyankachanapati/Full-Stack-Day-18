"""Tickets, status changes, comments and the SLA dashboard (async database access).

Day 17 performance changes (measured in 03-Evidence/50-performance):
- list tickets: the requester of every ticket was lazy-loaded one by one (N+1: 103 statements for
  100 tickets); now one extra IN query (selectinload).
- list comments: same for comment authors (63 statements for 60 comments -> 3).
- dashboard: counted in SQL; Python only checks the tickets close to their deadline
  (sla.overdue_windows).
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Response
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import selectinload

from ticket_api import errors, models, schemas, sla
from ticket_api.dependencies import (
    TICKET_ERRORS,
    AsyncAccessibleTicket,
    AsyncDb,
    Knowledge,
    Now,
    to_ticket,
)
from ticket_api.knowledge.store import Entry, safe_sync
from ticket_api.security import AsyncCurrentUser, visible_to
from ticket_service.models import Status
from ticket_service.service import ALLOWED_TRANSITIONS

router = APIRouter(tags=["tickets"])
Ticket = models.Ticket


def entry(ticket: models.Ticket) -> Entry:
    return Entry(
        ticket.id,
        ticket.title,
        ticket.description,
        ticket.requester_id,
        ticket.status,
        ticket.category,
    )


async def _overdue(db: AsyncDb, visible: Select, now: datetime) -> int:
    active = visible.where(Ticket.status.in_(sla.ACTIVE_STATUSES))
    windows = sla.overdue_windows(now)
    certain = or_(
        *(
            and_(Ticket.priority == p, Ticket.created_at < before)
            for p, (before, _) in windows.items()
        )
    )
    borderline = or_(
        *(
            and_(Ticket.priority == p, Ticket.created_at >= sure, Ticket.created_at < possible)
            for p, (sure, possible) in windows.items()
        )
    )
    counted = await db.scalar(select(func.count()).select_from(active.where(certain).subquery()))
    rows = await db.execute(
        active.where(borderline).with_only_columns(
            Ticket.status, Ticket.priority, Ticket.created_at
        )
    )
    return counted + sum(sla.is_overdue(s, p, c, now) for s, p, c in rows)


@router.get("/dashboard", responses=errors.responses(401))
async def dashboard(db: AsyncDb, user: AsyncCurrentUser, now: Now) -> schemas.Dashboard:
    visible = visible_to(select(Ticket), user)
    by_status = dict(
        (
            await db.execute(
                visible.with_only_columns(Ticket.status, func.count()).group_by(Ticket.status)
            )
        ).all()
    )
    counts = {status: by_status.get(status, 0) for status in sla.STATUSES}
    return schemas.Dashboard(
        total=sum(counts.values()),
        **counts,
        overdue=await _overdue(db, visible, now),
        sla_hours=sla.SLA_HOURS,
    )


@router.get("/tickets", responses=errors.responses(401, 422))
async def list_tickets(
    db: AsyncDb,
    user: AsyncCurrentUser,
    now: Now,
    status: schemas.Status | None = None,
    priority: schemas.Priority | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> schemas.TicketPage:
    query = visible_to(select(Ticket), user)
    if status:
        query = query.where(Ticket.status == status)
    if priority:
        query = query.where(Ticket.priority == priority)
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    page = query.options(selectinload(Ticket.requester)).order_by(Ticket.id.desc())
    rows = await db.scalars(page.limit(limit).offset(offset))
    return schemas.TicketPage(
        items=[to_ticket(t, now) for t in rows], total=total, limit=limit, offset=offset
    )


@router.post("/tickets", status_code=201, responses=errors.responses(401, 422))
async def create_ticket(
    data: schemas.TicketCreate, db: AsyncDb, user: AsyncCurrentUser, now: Now, response: Response
) -> schemas.Ticket:
    ticket = Ticket(
        **data.model_dump(), requester=user, status="open", created_at=now, updated_at=now
    )
    db.add(ticket)
    await db.commit()
    response.headers["Location"] = f"/tickets/{ticket.id}"
    return to_ticket(ticket, now)


@router.get("/tickets/{ticket_id}", responses=errors.responses(*TICKET_ERRORS))
async def get_ticket(ticket: AsyncAccessibleTicket, now: Now) -> schemas.Ticket:
    return to_ticket(ticket, now)


@router.patch("/tickets/{ticket_id}", responses=errors.responses(*TICKET_ERRORS))
async def update_ticket(
    ticket: AsyncAccessibleTicket,
    data: schemas.TicketUpdate,
    db: AsyncDb,
    now: Now,
    background: BackgroundTasks,
    knowledge: Knowledge,
) -> schemas.Ticket:
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(ticket, name, value)
    ticket.updated_at = now
    await db.commit()
    if ticket.status in ("resolved", "closed"):  # its text is in the knowledge base
        background.add_task(safe_sync, knowledge, entry(ticket))
    return to_ticket(ticket, now)


@router.patch("/tickets/{ticket_id}/status", responses=errors.responses(*TICKET_ERRORS, 409))
async def update_status(
    ticket: AsyncAccessibleTicket,
    data: schemas.StatusUpdate,
    db: AsyncDb,
    now: Now,
    background: BackgroundTasks,
    knowledge: Knowledge,
) -> schemas.Ticket:
    if Status(data.status) not in ALLOWED_TRANSITIONS[Status(ticket.status)]:
        raise errors.Conflict(f"Status cannot change from {ticket.status} to {data.status}.")
    ticket.status = data.status
    ticket.updated_at = now
    await db.commit()
    # Day 17: resolved/closed tickets enter the knowledge base, reopened ones leave it (after the
    # response is sent; a failure there never undoes the status change).
    background.add_task(safe_sync, knowledge, entry(ticket))
    return to_ticket(ticket, now)


@router.get("/tickets/{ticket_id}/comments", responses=errors.responses(*TICKET_ERRORS))
async def list_comments(ticket: AsyncAccessibleTicket, db: AsyncDb) -> list[schemas.Comment]:
    query = (
        select(models.Comment)
        .where(models.Comment.ticket_id == ticket.id)
        .options(selectinload(models.Comment.author))
        .order_by(models.Comment.id)
    )
    return (await db.scalars(query)).all()


@router.post(
    "/tickets/{ticket_id}/comments", status_code=201, responses=errors.responses(*TICKET_ERRORS)
)
async def create_comment(
    ticket: AsyncAccessibleTicket, data: schemas.CommentCreate, db: AsyncDb, user: AsyncCurrentUser
) -> schemas.Comment:
    comment = models.Comment(ticket_id=ticket.id, author=user, body=data.body)
    db.add(comment)
    await db.commit()
    return comment
