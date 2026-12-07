"""Password hashing, access tokens and the current user."""

import os
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import Select, false, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ticket_api import errors, models
from ticket_api.database import get_async_session, get_session

ALGORITHM = "HS256"
ISSUER = "ticket-api"
MINIMUM_SECRET_LENGTH = 32

hasher = PasswordHasher()  # Argon2id with a random salt for each password
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


def jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "")
    if len(secret) < MINIMUM_SECRET_LENGTH:
        raise RuntimeError(f"Set JWT_SECRET to at least {MINIMUM_SECRET_LENGTH} characters.")
    return secret


def token_lifetime() -> timedelta:
    return timedelta(minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "30")))


# Checked for unknown emails, so both failures take about the same time.
_UNUSED_HASH = hasher.hash(os.urandom(16).hex())


def create_token(user_id: int, now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    claims = {"sub": str(user_id), "iss": ISSUER, "iat": now, "exp": now + token_lifetime()}
    return jwt.encode(claims, jwt_secret(), algorithm=ALGORITHM)


def user_id_from_token(token: str | None) -> int:
    """The user id in a valid access token; anything else is 401."""
    if token is None:
        raise errors.Unauthenticated("Sign in to continue.")
    try:
        claims = jwt.decode(
            token,
            jwt_secret(),
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["sub", "iss", "iat", "exp"]},
        )
        return int(claims["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise errors.Unauthenticated("Your session has expired. Sign in again.") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise errors.Unauthenticated("The access token is not valid.") from exc


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_session)],
) -> models.User:
    user = db.get(models.User, user_id_from_token(token))
    if user is None:
        raise errors.Unauthenticated("The access token is not valid.")
    return user


async def get_current_user_async(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_async_session)],
) -> models.User:
    """Day 17: the same check for the async routes, on the request's async session."""
    user = await db.get(models.User, user_id_from_token(token))
    if user is None:
        raise errors.Unauthenticated("The access token is not valid.")
    return user


CurrentUser = Annotated[models.User, Depends(get_current_user)]
AsyncCurrentUser = Annotated[models.User, Depends(get_current_user_async)]


def require_agent(user: CurrentUser) -> models.User:
    if user.role != "agent":
        raise errors.Forbidden("Only agents can do this.")
    return user


def require_agent_async(user: AsyncCurrentUser) -> models.User:
    if user.role != "agent":
        raise errors.Forbidden("Only agents can do this.")
    return user


async def authenticate_async(db: AsyncSession, email: str, password: str) -> models.User | None:
    """Day 17: async lookup; the Argon2 check (CPU work, ~50 ms) runs in a worker thread so it does
    not block the event loop."""
    user = await db.scalar(select(models.User).where(models.User.email == email.strip().lower()))
    try:
        await run_in_threadpool(
            hasher.verify, user.password_hash if user else _UNUSED_HASH, password
        )
    except (VerificationError, InvalidHashError):
        return None
    return user


def can_access(user: models.User, ticket: models.Ticket) -> bool:
    """Agents work on all tickets, employees only on their own. Anything else is refused."""
    if user.role == "agent":
        return True
    return user.role == "employee" and ticket.requester_id == user.id


def visible_to(query: Select, user: models.User) -> Select:
    """Limits a ticket query to what the user may see, with the same rule as can_access.
    Moved here from main.py on Day 15 so the agent tools use the same rule as the REST API."""
    if user.role == "agent":
        return query
    if user.role == "employee":
        return query.where(models.Ticket.requester_id == user.id)
    return query.where(false())
