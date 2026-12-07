"""Every model call is observed in one place: a span with the gen_ai attributes (model, tokens),
Prometheus
metrics, a JSON log line and one `llm_usage` row (for the daily cost report). Prompts and answers
are never
recorded, only counts and timings.

`ObservedProvider` wraps any Provider (Groq in production, fakes in tests). The agent (OpenAI
Agents SDK) has its
own client, so its run is recorded with `observe_agent_run` from the usage the SDK reports.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

from opentelemetry.trace import SpanKind, Status, StatusCode
from sqlalchemy.orm import Session

from ticket_api import models
from ticket_api.ai.provider import Completion, Message, Provider, ProviderError, StreamEvent, Usage
from ticket_api.observability import metrics, pricing
from ticket_api.observability.context import request_id_var
from ticket_api.observability.tracing import tracer

logger = logging.getLogger("ticket_api.llm")


@dataclass
class LlmCall:
    operation: str
    provider: str
    model: str
    status: str = "ok"
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    estimated_cost_usd: float = 0.0
    trace_id: str | None = None


class UsageRecorder:
    """Writes one llm_usage row per call with its own short session. A failure here is logged and
    never
    breaks the user's request."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self.session_factory = session_factory

    def record(self, call: LlmCall) -> None:
        try:
            with self.session_factory() as db:
                db.add(
                    models.LlmUsage(
                        operation=call.operation,
                        provider=call.provider,
                        model=call.model,
                        status=call.status,
                        input_tokens=call.input_tokens,
                        output_tokens=call.output_tokens,
                        latency_ms=call.latency_ms,
                        estimated_cost_usd=call.estimated_cost_usd,
                        request_id=request_id_var.get(),
                        trace_id=call.trace_id,
                    )
                )
                db.commit()
        except Exception:
            logger.warning("llm_usage_not_recorded", exc_info=True)


def _finish(call: LlmCall, span, started: float, recorder: UsageRecorder | None) -> None:
    call.latency_ms = round((time.perf_counter() - started) * 1000)
    call.estimated_cost_usd = pricing.estimate(call.model, call.input_tokens, call.output_tokens)
    context = span.get_span_context()
    call.trace_id = format(context.trace_id, "032x") if context.is_valid else None
    span.set_attribute("gen_ai.response.model", call.model)
    span.set_attribute("gen_ai.usage.input_tokens", call.input_tokens)
    span.set_attribute("gen_ai.usage.output_tokens", call.output_tokens)
    span.set_attribute("llm.latency_ms", call.latency_ms)
    span.set_attribute("llm.estimated_cost_usd", call.estimated_cost_usd)
    span.set_attribute("llm.status", call.status)
    if call.status != "ok":
        span.set_status(Status(StatusCode.ERROR, call.status))
    labels = {"operation": call.operation, "model": call.model}
    metrics.llm_requests.labels(**labels, status=call.status).inc()
    metrics.llm_latency.labels(**labels).observe(call.latency_ms / 1000)
    metrics.llm_tokens.labels(**labels, direction="input").inc(call.input_tokens)
    metrics.llm_tokens.labels(**labels, direction="output").inc(call.output_tokens)
    metrics.llm_cost.labels(**labels).inc(call.estimated_cost_usd)
    logger.info(
        "llm_call",
        extra={
            "fields": {
                "operation": call.operation,
                "provider": call.provider,
                "model": call.model,
                "status": call.status,
                "input_tokens": call.input_tokens,
                "output_tokens": call.output_tokens,
                "latency_ms": call.latency_ms,
                "estimated_cost_usd": round(call.estimated_cost_usd, 8),
            }
        },
    )
    if recorder is not None:
        recorder.record(call)


def _attributes(operation: str, provider: str, model: str) -> dict:
    return {
        "gen_ai.system": provider,
        "gen_ai.operation.name": "chat",
        "gen_ai.request.model": model,
        "llm.operation": operation,
    }


@contextmanager
def llm_span(operation: str, provider: str, model: str) -> Iterator:
    with tracer().start_as_current_span(
        f"chat {model}", kind=SpanKind.CLIENT, attributes=_attributes(operation, provider, model)
    ) as span:
        yield span


class ObservedProvider:
    """A Provider that records every call. Behaviour (results and errors) is unchanged."""

    def __init__(
        self, inner: Provider, operation: str, recorder: UsageRecorder | None = None
    ) -> None:
        self.inner, self.operation, self.recorder = inner, operation, recorder
        self.name, self.model = inner.name, inner.model

    def complete(
        self, messages: Sequence[Message], *, json_schema: dict | None, max_tokens: int
    ) -> Completion:
        call = LlmCall(self.operation, self.name, self.model)
        started = time.perf_counter()
        with llm_span(self.operation, self.name, self.model) as span:
            try:
                completion = self.inner.complete(
                    messages, json_schema=json_schema, max_tokens=max_tokens
                )
            except ProviderError as exc:
                call.status = f"error:{exc.kind}"
                _finish(call, span, started, self.recorder)
                raise
            call.model = completion.model or self.model
            call.input_tokens = completion.usage.input_tokens
            call.output_tokens = completion.usage.output_tokens
            _finish(call, span, started, self.recorder)
            return completion

    async def stream(
        self, messages: Sequence[Message], *, max_tokens: int
    ) -> AsyncIterator[StreamEvent]:
        """The span is started here but not made current: an async generator runs in its caller's
        context between yields, so a current span would leak into the caller."""
        call = LlmCall(self.operation, self.name, self.model)
        started = time.perf_counter()
        usage = Usage()
        span = tracer().start_span(
            f"chat {self.model}",
            kind=SpanKind.CLIENT,
            attributes=_attributes(self.operation, self.name, self.model),
        )
        try:
            async for event in self.inner.stream(messages, max_tokens=max_tokens):
                if event.usage is not None:
                    usage = event.usage
                yield event
        except ProviderError as exc:
            call.status = f"error:{exc.kind}"
            raise
        except (GeneratorExit, asyncio.CancelledError):
            call.status = "cancelled"  # closed before the end (client went away)
            raise
        finally:
            call.input_tokens, call.output_tokens = usage.input_tokens, usage.output_tokens
            _finish(call, span, started, None)
            span.end()
            if self.recorder is not None:
                await asyncio.to_thread(self.recorder.record, call)


@contextmanager
def observe_agent_run(
    provider: str, model: str, recorder: UsageRecorder | None
) -> Iterator[LlmCall]:
    """Wraps one agent run (several model calls inside the SDK). The caller fills in the tokens
    from the
    SDK's usage and sets `status` when the run fails."""
    call = LlmCall("agent", provider, model)
    started = time.perf_counter()
    with llm_span("agent", provider, model) as span:
        try:
            yield call
        except Exception as exc:
            call.status = f"error:{type(exc).__name__}"
            raise
        finally:
            _finish(call, span, started, recorder)
