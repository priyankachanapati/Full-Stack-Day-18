"""AI triage and the streaming assistant (Day 14). These routes keep the synchronous session: the
triage module and its records use the sync ORM API, and FastAPI runs them in a worker thread."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from ticket_api import errors, models, schemas, security
from ticket_api.ai import chat as ai_chat
from ticket_api.ai import records
from ticket_api.ai.provider import ProviderError
from ticket_api.dependencies import (
    TICKET_ERRORS,
    AccessibleTicket,
    AiProvider,
    Db,
    Now,
    Triager,
    UsageLog,
    to_ticket,
)
from ticket_api.observability.llm import ObservedProvider
from ticket_api.security import CurrentUser

router = APIRouter(tags=["ai"])


@router.post(
    "/tickets/{ticket_id}/triage",
    dependencies=[Depends(security.require_agent)],
    responses=errors.responses(*TICKET_ERRORS),
)
def triage_ticket(
    ticket: AccessibleTicket, db: Db, user: CurrentUser, now: Now, triager: Triager
) -> schemas.Triage:
    """Suggests category, priority and a reply. Changes nothing on the ticket."""
    result = triager.suggest(ticket.title, ticket.description)
    records.record_suggestion(db, result, ticket.id, user.id, now)
    return records.to_schema(result)


@router.post(
    "/tickets/{ticket_id}/triage/decision",
    dependencies=[Depends(security.require_agent)],
    responses=errors.responses(*TICKET_ERRORS, 409),
)
def save_triage_decision(
    ticket: AccessibleTicket,
    data: schemas.TriageDecisionCreate,
    db: Db,
    user: CurrentUser,
    now: Now,
) -> schemas.TriageDecisionResult:
    """Applies the agent's final category, priority and reply, and logs the decision."""
    log, decision, comment = records.apply_decision(db, ticket, data, user, now)
    return schemas.TriageDecisionResult(
        request_id=log.request_id,
        decision=decision,
        ticket=to_ticket(ticket, now),
        comment_id=comment.id if comment else None,
    )


@router.get(
    "/triage-log",
    dependencies=[Depends(security.require_agent)],
    responses=errors.responses(401, 403, 422),
)
def triage_log(
    db: Db, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[schemas.TriageLogEntry]:
    query = select(models.TriageLog).order_by(models.TriageLog.created_at.desc()).limit(limit)
    return db.scalars(query).all()


@router.post(
    "/chat",
    dependencies=[Depends(security.get_current_user)],
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Newline-delimited JSON events",
            "content": {"application/x-ndjson": {}},
        },
        **errors.responses(401, 422, 429, 503),
    },
)
async def chat(
    data: schemas.ChatRequest, request: Request, provider: AiProvider, recorder: UsageLog
) -> StreamingResponse:
    """Streams the assistant's answer as delta events, then a done or error event."""
    if provider is None:
        raise errors.ServiceUnavailable("The AI assistant is not configured on this server.")
    provider = ObservedProvider(provider, "chat", recorder)
    history = [m.model_dump() for m in data.messages]
    try:
        first, events = await ai_chat.open_stream(provider, history)
    except ProviderError as exc:
        if exc.kind == "rate_limited":
            wait = int(exc.retry_after or 10)
            message = "The AI assistant is busy. Try again shortly."
            raise errors.TooManyRequests(message, wait) from exc
        raise errors.ServiceUnavailable(
            "The AI assistant is not available right now. Try again later.", 30
        ) from exc
    return StreamingResponse(
        ai_chat.relay(first, events, provider, request.is_disconnected),
        media_type="application/x-ndjson",
    )
