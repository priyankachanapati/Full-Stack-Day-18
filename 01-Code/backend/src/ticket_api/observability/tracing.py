"""OpenTelemetry traces. Export only when OTEL_EXPORTER_OTLP_ENDPOINT is set (for example the
Jaeger container);
without it the spans are created by no-op tracers and cost almost nothing.

Privacy: server spans keep the route and the path, never the query string (search text), the client
address or
headers; database spans keep the SQL with placeholders, never the parameters; model spans keep
model, tokens,
latency and cost, never prompts or answers.
"""

import os

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span
from sqlalchemy import Engine

TRACER_NAME = "ticket_api"
REDACTED = "redacted"
_PATH_ONLY = ("http.target", "http.url", "url.full")  # these carry the query string
_DROP = (
    "url.query",
    "net.peer.ip",
    "client.address",
    "http.client_ip",
    "net.sock.peer.addr",
    "http.user_agent",
    "user_agent.original",
)


def tracer() -> trace.Tracer:
    return trace.get_tracer(TRACER_NAME)


def configure_provider() -> bool:
    """Installs the exporting provider when an OTLP endpoint is configured. Returns True if it
    did."""
    if not os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return False
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    resource = Resource.create(
        {
            "service.name": os.getenv("OTEL_SERVICE_NAME", "ticket-api"),
            "deployment.environment": os.getenv("APP_ENV", "local"),
        }
    )
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return True


def scrub_server_span(span: Span, scope: dict) -> None:
    """Runs when a server span starts: no query string, client address or user agent."""
    if not span.is_recording():
        return
    present = getattr(span, "attributes", None) or {}
    path = scope.get("path", "")
    for name in _PATH_ONLY:
        if name in present:
            span.set_attribute(name, path)
    for name in _DROP:
        if name in present:
            span.set_attribute(name, REDACTED)


def instrument_app(app: FastAPI) -> None:
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="/health,/health/live,/metrics",
        server_request_hook=scrub_server_span,
        exclude_spans=["receive", "send"],
    )


def instrument_engines(*engines: Engine) -> None:
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument(engines=list(engines), enable_commenter=False)
