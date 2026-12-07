"""Registration, sign-in and users (async database access)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from ticket_api import errors, models, schemas, security
from ticket_api.dependencies import AsyncDb
from ticket_api.security import AsyncCurrentUser

router = APIRouter(tags=["auth"])


@router.post("/users", status_code=201, responses=errors.responses(409, 422))
async def register(data: schemas.UserCreate, db: AsyncDb) -> schemas.User:
    """Everyone registers as an employee; the client cannot choose a role."""
    password_hash = await run_in_threadpool(security.hasher.hash, data.password.get_secret_value())
    user = models.User(
        name=data.name, email=data.email, password_hash=password_hash, role="employee"
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise errors.Conflict("A user with this email already exists.") from exc
    return user


@router.post("/token", responses=errors.responses(401, 422))
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], db: AsyncDb
) -> schemas.Token:
    user = await security.authenticate_async(db, form.username, form.password)
    if user is None:
        raise errors.Unauthenticated("Email or password is not correct.")
    return schemas.Token(
        access_token=security.create_token(user.id),
        expires_in=int(security.token_lifetime().total_seconds()),
    )


@router.get("/users/me", responses=errors.responses(401))
async def me(user: AsyncCurrentUser) -> schemas.User:
    return user


@router.get(
    "/users",
    dependencies=[Depends(security.require_agent_async)],
    responses=errors.responses(401, 403),
)
async def list_users(db: AsyncDb) -> list[schemas.User]:
    return (await db.scalars(select(models.User).order_by(models.User.id))).all()
