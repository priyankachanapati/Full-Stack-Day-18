"""The Ticket API application: middleware, error handling and the APIRouter modules (Day 17 split).

Names that tests and tools imported from here before the split are re-exported below."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from ticket_api import config, database, errors, security
from ticket_api.dependencies import (  # noqa: F401  (re-exported for tests and tools)
    get_agent_client,
    get_agent_settings,
    get_knowledge_base,
    get_now,
    get_provider,
    get_triage_service,
)
from ticket_api.observability import logs, tracing
from ticket_api.observability.middleware import RequestTelemetry
from ticket_api.routers import agent, ai, auth, knowledge, ops, system, tickets


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    config.validate()  # Day 18: refuse to start with missing or invalid settings (names only)
    security.jwt_secret()  # refuse to start without a proper signing secret
    logs.configure()
    yield


docs = os.getenv("ENABLE_DOCS") == "1"
app = FastAPI(
    title="Ticket API",
    version="2.5.0",
    lifespan=lifespan,
    docs_url="/docs" if docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if docs else None,
)
errors.register(app)
app.add_middleware(errors.UnexpectedErrors)  # Day 17: added before CORS, so CORS wraps it

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PATCH"],
        expose_headers=["Retry-After", "Server-Timing", "X-Request-ID"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def security_headers(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


for module in (system, auth, tickets, ai, agent, knowledge, ops):
    app.include_router(module.router)

# Day 18: request id, http_request log line and metrics for every request (outermost app
# middleware), and
# OpenTelemetry server and database spans (exported only when OTEL_EXPORTER_OTLP_ENDPOINT is set).
app.add_middleware(RequestTelemetry)
tracing.configure_provider()
tracing.instrument_app(app)
tracing.instrument_engines(database.engine, database.async_engine.sync_engine)


def custom_openapi() -> dict:
    if app.openapi_schema is None:
        spec = get_openapi(title=app.title, version=app.version, routes=app.routes)
        parts = spec["components"]["schemas"]
        problem = dict(errors.PROBLEM_SCHEMA)
        parts.update(problem.pop("$defs"))
        parts["Problem"] = problem
        for unused in ("HTTPValidationError", "ValidationError"):
            parts.pop(unused, None)
        app.openapi_schema = spec
    return app.openapi_schema


app.openapi = custom_openapi
