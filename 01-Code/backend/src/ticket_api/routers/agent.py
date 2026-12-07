"""Day 15 Ticket Assistant (OpenAI Agents SDK + Groq + ticket MCP server); sync session as
before."""

import json
from typing import Annotated

from fastapi import APIRouter, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from ticket_api import errors, models, schemas
from ticket_api.agent import approvals as agent_approvals
from ticket_api.agent import audit as agent_audit
from ticket_api.agent import executor as agent_executor
from ticket_api.agent import runner as agent_runner
from ticket_api.dependencies import AgentClient, AgentConfig, Db, Now, UsageLog, get_now
from ticket_api.security import CurrentUser

router = APIRouter(tags=["agent"])


def trace_calls(db: Session, trace_id: str) -> list[schemas.AgentToolCall]:
    query = select(models.AgentToolCall).where(models.AgentToolCall.trace_id == trace_id)
    rows = db.scalars(query.order_by(models.AgentToolCall.id)).all()
    return [
        schemas.AgentToolCall.model_validate(
            {**row.__dict__, "arguments": json.loads(row.arguments)}
        )
        for row in rows
    ]


def pending_out(action: models.AgentAction, db: Session) -> schemas.AgentPendingAction:
    ticket = db.get(models.Ticket, action.ticket_id)
    return schemas.AgentPendingAction(
        id=action.id,
        ticket_id=action.ticket_id,
        ticket_title=ticket.title if ticket else "",
        body=action.body,
        status=action.status,
        expires_at=action.expires_at,
    )


@router.post("/agent/ask", responses=errors.responses(401, 422, 503))
async def agent_ask(
    data: schemas.AgentAskRequest,
    db: Db,
    user: CurrentUser,
    client: AgentClient,
    settings: AgentConfig,
    recorder: UsageLog,
) -> schemas.AgentAskResponse:
    """Runs the Ticket Assistant for the signed-in person. Read tools run directly; a comment is
    only proposed (status approval_required) and needs the person's decision."""
    if client is None:
        raise errors.ServiceUnavailable("The Ticket Assistant is not configured on this server.")
    history = [m.model_dump() for m in data.history]
    reply = await agent_runner.ask(
        db, user, data.message, history, client, settings, get_now, recorder
    )
    return schemas.AgentAskResponse(
        trace_id=reply.trace_id,
        status=reply.status,
        answer=reply.answer,
        pending_action=pending_out(reply.pending, db) if reply.pending else None,
        tool_calls=trace_calls(db, reply.trace_id),
        error_kind=reply.error_kind,
    )


@router.post("/agent/actions/{action_id}/decision", responses=errors.responses(401, 404, 409, 422))
async def agent_decision(
    action_id: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")],
    data: schemas.AgentDecisionRequest,
    db: Db,
    user: CurrentUser,
    now: Now,
    settings: AgentConfig,
) -> schemas.AgentDecisionResult:
    """The human approval step. Only the person who asked can decide; the decision is the only
    way an approval is created. Approve + execute writes through the ticket MCP server."""
    action = db.get(models.AgentAction, action_id)
    if action is None or action.user_id != user.id:
        raise errors.ApiError(404, "not-found", "Not found", "No such approval request.")
    try:
        action = agent_approvals.decide(
            db, action_id=action_id, user=user, approve=data.decision == "approve", now=now
        )
    except agent_approvals.ApprovalError as exc:
        raise errors.Conflict(str(exc)) from exc
    approval = "approved" if data.decision == "approve" else "rejected"
    agent_audit.record(
        db,
        trace_id=action.trace_id,
        user_id=user.id,
        source="human",
        tool="approval_decision",
        arguments={"action_id": action.id[:8] + "...", "ticket_id": action.ticket_id},
        status="ok",
        approval=approval,
        duration_ms=0,
        now=now,
    )
    status, comment_id, message = approval, None, f"The comment was {approval}; nothing written."
    if data.decision == "approve" and not data.execute:
        message = "Approved. An MCP client can now call add_comment with this approval id."
    if data.decision == "approve" and data.execute:
        written, comment_id, message = await agent_executor.execute(db, user, action, settings)
        status = "executed" if written else "failed"
    return schemas.AgentDecisionResult(
        action_id=action.id,
        trace_id=action.trace_id,
        status=status,
        comment_id=comment_id,
        message=message,
        tool_calls=trace_calls(db, action.trace_id),
    )


@router.get("/agent/traces/{trace_id}", responses=errors.responses(401, 404, 422))
def agent_trace(
    trace_id: Annotated[str, Path(pattern=r"^[0-9a-f]{32}$")], db: Db, user: CurrentUser
) -> list[schemas.AgentToolCall]:
    """The tool-call log of one request. Employees see their own traces; agents see all."""
    calls = trace_calls(db, trace_id)
    owner = db.scalar(
        select(models.AgentToolCall.user_id).where(models.AgentToolCall.trace_id == trace_id)
    )
    if not calls or (user.role != "agent" and owner != user.id):
        raise errors.ApiError(404, "not-found", "Not found", "No such trace.")
    return calls
