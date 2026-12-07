"""Prometheus metrics. Labels are route templates and model names only (never ids or text), so the
number
of series stays small and nothing personal ends up in the metrics."""

from prometheus_client import Counter, Histogram

LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)
LLM_BUCKETS = (0.1, 0.25, 0.5, 1, 2, 3, 5, 8, 13, 20, 30, 60)

http_requests = Counter(
    "ticket_api_http_requests", "HTTP requests handled", ["method", "route", "status"]
)
http_errors = Counter(
    "ticket_api_http_errors",
    "HTTP responses with status 400 or higher",
    ["method", "route", "status_class"],
)
http_latency = Histogram(
    "ticket_api_http_request_duration_seconds",
    "Time to handle an HTTP request (until the response body is sent)",
    ["method", "route"],
    buckets=LATENCY_BUCKETS,
)
llm_requests = Counter("ticket_api_llm_requests", "Model calls", ["operation", "model", "status"])
llm_latency = Histogram(
    "ticket_api_llm_request_duration_seconds",
    "Model call latency",
    ["operation", "model"],
    buckets=LLM_BUCKETS,
)
llm_tokens = Counter(
    "ticket_api_llm_tokens", "Tokens used by model calls", ["operation", "model", "direction"]
)
llm_cost = Counter(
    "ticket_api_llm_estimated_cost_usd",
    "Estimated model cost in USD (see pricing.json)",
    ["operation", "model"],
)
