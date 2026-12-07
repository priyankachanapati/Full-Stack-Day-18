"""Health checks (Day 18) and Prometheus metrics.

/health      readiness: the app is up AND its critical dependency (the database) answers. 503
otherwise, so
             Docker, Compose and a load balancer stop sending traffic. The body never contains the
             error,
             host names or connection strings.
/health/live liveness: the process answers; no dependency is touched (restarting would not fix a
database).
"""

import asyncio
import logging
import os

from fastapi import APIRouter, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from ticket_api import schemas
from ticket_api.dependencies import AsyncDb

router = APIRouter(tags=["system"])
logger = logging.getLogger("ticket_api.health")


def _timeout() -> float:
    return float(os.getenv("HEALTH_TIMEOUT_SECONDS") or 2)


@router.get(
    "/health",
    response_model_exclude_none=True,
    responses={
        503: {"description": "A critical dependency is unreachable", "model": schemas.Health}
    },
)
async def health(db: AsyncDb, response: Response) -> schemas.Health:
    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=_timeout())
    except Exception as exc:  # any failure means "not ready"; details only in the log
        logger.warning(
            "health_check_failed",
            extra={"fields": {"dependency": "database", "error_type": type(exc).__name__}},
        )
        response.status_code = 503
        return schemas.Health(status="unavailable", checks={"database": "unreachable"})
    return schemas.Health(status="ok", checks={"database": "ok"})


@router.get("/health/live", response_model_exclude_none=True)
def live() -> schemas.Health:
    return schemas.Health(status="ok")


@router.get("/metrics", include_in_schema=False)
def prometheus_metrics() -> Response:
    """Counts and timings by route template and model only. Not forwarded by the web container."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
