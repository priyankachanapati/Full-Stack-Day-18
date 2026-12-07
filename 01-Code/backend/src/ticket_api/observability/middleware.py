"""Per-request telemetry as plain ASGI middleware (so streamed responses are timed to their last
byte):
request id (X-Request-ID in and out), one `http_request` log line, and the HTTP metrics.

Only the route template is recorded (`/tickets/{ticket_id}`), never the real path with ids or the
query
string, which can contain search text."""

import logging
import time

from ticket_api.observability import metrics
from ticket_api.observability.context import new_request_id, request_id_var

logger = logging.getLogger("ticket_api.http")
QUIET_ROUTES = {"/health", "/health/live", "/metrics"}  # polled every few seconds: debug level only


def route_template(scope) -> str:
    """The matched route's template; the router stores it in the (shared) scope. Requests that
    match no route are counted under one label, so random URLs cannot create new series."""
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else "unmatched"


class RequestTelemetry:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        incoming = headers.get(b"x-request-id", b"").decode("latin-1")
        request_id = new_request_id(incoming)
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status = 500

        async def send_with_id(message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", [])
                message["headers"] = [
                    *message["headers"],
                    (b"x-request-id", request_id.encode("latin-1")),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            elapsed = time.perf_counter() - started
            route = route_template(scope)
            method = scope.get("method", "")
            metrics.http_requests.labels(method, route, str(status)).inc()
            metrics.http_latency.labels(method, route).observe(elapsed)
            if status >= 400:
                metrics.http_errors.labels(method, route, f"{status // 100}xx").inc()
            level = logging.DEBUG if route in QUIET_ROUTES and status < 400 else logging.INFO
            if status >= 500:
                level = logging.ERROR
            logger.log(
                level,
                "http_request",
                extra={
                    "fields": {
                        "method": method,
                        "route": route,
                        "status": status,
                        "duration_ms": round(elapsed * 1000, 1),
                    }
                },
            )
            request_id_var.reset(token)
