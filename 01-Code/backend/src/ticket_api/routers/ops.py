"""Day 18: daily LLM usage and estimated cost, from the llm_usage table (agents only)."""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select

from ticket_api import errors, models, schemas, security
from ticket_api.dependencies import AsyncDb, Now
from ticket_api.observability import pricing

router = APIRouter(tags=["ops"])


@router.get(
    "/ops/llm-usage",
    dependencies=[Depends(security.require_agent_async)],
    responses=errors.responses(401, 403, 422),
)
async def llm_usage(
    db: AsyncDb, now: Now, days: Annotated[int, Query(ge=1, le=90)] = 7
) -> schemas.LlmUsageReport:
    """Requests, errors, tokens, latency and estimated cost per UTC day and model."""
    since = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    usage = models.LlmUsage
    day = func.date(usage.created_at)
    query = (
        select(
            day.label("day"),
            usage.model,
            func.count().label("requests"),
            func.sum(case((usage.status != "ok", 1), else_=0)).label("errors"),
            func.sum(usage.input_tokens).label("input_tokens"),
            func.sum(usage.output_tokens).label("output_tokens"),
            func.avg(usage.latency_ms).label("avg_latency_ms"),
            func.max(usage.latency_ms).label("max_latency_ms"),
            func.sum(usage.estimated_cost_usd).label("cost"),
        )
        .where(usage.created_at >= since)
        .group_by(day, usage.model)
        .order_by(day.desc(), usage.model)
    )
    rows = [
        schemas.LlmUsageDay(
            day=str(row.day),
            model=row.model,
            requests=row.requests,
            errors=int(row.errors or 0),
            input_tokens=int(row.input_tokens or 0),
            output_tokens=int(row.output_tokens or 0),
            avg_latency_ms=round(float(row.avg_latency_ms or 0)),
            max_latency_ms=int(row.max_latency_ms or 0),
            estimated_cost_usd=round(float(row.cost or 0), 8),
            priced=pricing.price(row.model) is not None,
        )
        for row in (await db.execute(query)).all()
    ]
    table = pricing.table()
    return schemas.LlmUsageReport(
        days=days,
        since=since.date().isoformat(),
        rows=rows,
        total_tokens=sum(r.input_tokens + r.output_tokens for r in rows),
        total_estimated_cost_usd=round(sum(r.estimated_cost_usd for r in rows), 8),
        pricing_source=table["source"],
        pricing_read_on=table["read_on"],
        pricing_note=table["note"],
        prices=[
            schemas.ModelPrice(
                model=name, input_usd_per_million=p["input"], output_usd_per_million=p["output"]
            )
            for name, p in table["models"].items()
        ],
    )
