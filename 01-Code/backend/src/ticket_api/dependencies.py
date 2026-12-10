"""Day 17: dependencies shared by the APIRouter modules (moved out of main.py unchanged, plus the
async versions). Tests override these functions through app.dependency_overrides, as before."""

import logging
import os
from datetime import datetime
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, selectinload

from ticket_api import errors, models, schemas, security, sla
from ticket_api.agent import runner as agent_runner
from ticket_api.ai.provider import Provider, build_provider
from ticket_api.ai.settings import AiSettings
from ticket_api.ai.triage import TriageService
from ticket_api.database import SessionLocal, get_async_session, get_session
from ticket_api.knowledge.embeddings import MiniLmEmbedder
from ticket_api.knowledge.store import KnowledgeBase
from ticket_api.observability.llm import ObservedProvider, UsageRecorder
from ticket_api.security import AsyncCurrentUser, CurrentUser
from ticket_service.models import Status
from ticket_service.service import ALLOWED_TRANSITIONS

logger = logging.getLogger("ticket_api")

Db = Annotated[Session, Depends(get_session)]
AsyncDb = Annotated[AsyncSession, Depends(get_async_session)]
TICKET_ERRORS = (401, 403, 404, 422)


def get_now() -> datetime:
    return models.utc_now()


Now = Annotated[datetime, Depends(get_now)]


def to_ticket(ticket: models.Ticket, now: datetime) -> schemas.Ticket:
    """Needs ticket.requester loaded (async routes load it with selectinload)."""
    allowed = ALLOWED_TRANSITIONS[Status(ticket.status)]
    return schemas.Ticket.model_validate(
        {
            **{c.name: getattr(ticket, c.name) for c in models.Ticket.__table__.columns},
            "requester_name": ticket.requester.name,
            "due_at": sla.due_at(ticket.priority, ticket.created_at),
            "is_overdue": sla.is_overdue(ticket.status, ticket.priority, ticket.created_at, now),
            "allowed_transitions": [s.value for s in Status if s in allowed],
        }
    )


def _checked(ticket: models.Ticket | None, ticket_id: int, user: models.User) -> models.Ticket:
    if ticket is None:
        raise errors.NotFound("Ticket", ticket_id)
    if not security.can_access(user, ticket):
        raise errors.Forbidden("You can only use your own tickets.")
    return ticket


def accessible_ticket(ticket_id: int, db: Db, user: CurrentUser) -> models.Ticket:
    """The only way a (sync) endpoint gets a ticket: it exists and the user may use it."""
    return _checked(db.get(models.Ticket, ticket_id), ticket_id, user)


async def accessible_ticket_async(
    ticket_id: int, db: AsyncDb, user: AsyncCurrentUser
) -> models.Ticket:
    """The same rule for the async routes; the requester is loaded in the same round trip."""
    ticket = await db.get(models.Ticket, ticket_id, options=[selectinload(models.Ticket.requester)])
    return _checked(ticket, ticket_id, user)


AccessibleTicket = Annotated[models.Ticket, Depends(accessible_ticket)]
AsyncAccessibleTicket = Annotated[models.Ticket, Depends(accessible_ticket_async)]


@lru_cache
def get_provider() -> Provider | None:
    """The configured model provider, or None (no key): then only manual triage is offered."""
    return build_provider()


AiProvider = Annotated[Provider | None, Depends(get_provider)]


@lru_cache
def get_usage_recorder() -> UsageRecorder:
    """Day 18: writes one llm_usage row per model call (own session; tests point it at their
    database)."""
    return UsageRecorder(SessionLocal)


UsageLog = Annotated[UsageRecorder, Depends(get_usage_recorder)]


def get_triage_service(provider: AiProvider, recorder: UsageLog) -> TriageService:
    observed = ObservedProvider(provider, "triage", recorder) if provider else None
    return TriageService(observed, max_retries=AiSettings.from_env().max_retries)


Triager = Annotated[TriageService, Depends(get_triage_service)]


@lru_cache
def get_agent_settings() -> agent_runner.AgentSettings:
    return agent_runner.AgentSettings.from_env()


AgentConfig = Annotated[agent_runner.AgentSettings, Depends(get_agent_settings)]


@lru_cache
def get_agent_client() -> AsyncOpenAI | None:
    """The model client for the agent, or None without GROQ_API_KEY."""
    return agent_runner.build_client(get_agent_settings())


AgentClient = Annotated[AsyncOpenAI | None, Depends(get_agent_client)]


@lru_cache
def get_knowledge_base() -> KnowledgeBase | None:
    """Day 17: the resolved-ticket vector store (ChromaDB in KNOWLEDGE_DIR, local MiniLM model).
    None when switched off (KNOWLEDGE_ENABLED=0) or when it cannot be opened."""
    if os.getenv("KNOWLEDGE_ENABLED", "1") == "0":
        return None
    try:
        path = os.getenv("KNOWLEDGE_DIR", "knowledge-db")
        return KnowledgeBase.persistent(path, MiniLmEmbedder())
    except Exception:
        logger.warning("knowledge base could not be opened", exc_info=True)
        return None


Knowledge = Annotated[KnowledgeBase | None, Depends(get_knowledge_base)]
