"""AI triage: masked ticket in, validated suggestion out, or a manual-triage fallback.

Reliability rules (Day 14 lab):
- The model is asked for JSON with a strict JSON Schema, and the answer is still validated here
  with Pydantic. Nothing the model returns reaches the API response without passing validation.
- Invalid output is retried once, with the validation error told to the model.
- Timeouts, rate limits and provider outages are retried up to `max_retries` times with a short
  backoff. Errors that cannot succeed on retry (bad key, bad request) are not retried.
- When no valid suggestion can be produced the result says so; it never contains made-up values.
"""

import hashlib
import json
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from ticket_api.ai import pii
from ticket_api.ai.provider import Provider, ProviderError, Usage
from ticket_api.schemas import Category, Priority

logger = logging.getLogger("ticket_api.ai")

PROMPT_VERSION = "triage-v1"
PROMPT = (Path(__file__).parent / "prompts" / f"{PROMPT_VERSION}.md").read_text()

CATEGORIES: tuple[str, ...] = get_args(Category)
PRIORITIES: tuple[str, ...] = get_args(Priority)
MAX_TOKENS = 1024


class TriageSuggestion(BaseModel):
    """What the model must return. Values outside the allowed sets are rejected."""

    model_config = ConfigDict(extra="forbid")

    category: Category
    priority: Priority
    reply: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
    confidence: Annotated[float, Field(ge=0, le=1)]


# Written by hand because strict mode accepts only a subset of JSON Schema (no length limits).
JSON_SCHEMA = {
    "name": "ticket_triage",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "priority": {"type": "string", "enum": list(PRIORITIES)},
            "reply": {"type": "string"},
            "reason": {"type": "string"},
            "confidence": {"type": "number"},
        },
        "required": ["category", "priority", "reply", "reason", "confidence"],
        "additionalProperties": False,
    },
}


@dataclass
class TriageResult:
    request_id: str
    status: Literal["ok", "unavailable"]
    suggestion: TriageSuggestion | None
    provider: str
    model: str
    prompt_version: str
    attempts: int
    usage: Usage
    latency_ms: int
    error_kind: str | None
    emails_masked: int
    phones_masked: int
    invalid_outputs: int = 0
    raw_errors: list[str] = field(default_factory=list)

    @property
    def reply_sha256(self) -> str | None:
        return reply_hash(self.suggestion.reply) if self.suggestion else None


def reply_hash(reply: str) -> str:
    return hashlib.sha256(reply.strip().encode()).hexdigest()


def build_messages(title: str, description: str) -> tuple[list[dict[str, str]], pii.Masked]:
    masked = pii.mask(f"Title: {title}\nDescription: {description}")
    return [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": f"<ticket>\n{masked.text}\n</ticket>"},
    ], masked


def parse(text: str) -> TriageSuggestion:
    """Raises ValueError with a short reason when the text is not a valid suggestion."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"not valid JSON ({exc.msg})") from exc
    try:
        return TriageSuggestion.model_validate(data)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'value'}: {e['msg']}" for e in exc.errors()
        )
        raise ValueError(f"does not match the schema ({problems})") from exc


class TriageService:
    def __init__(
        self,
        provider: Provider | None,
        max_retries: int = 2,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.provider, self.max_retries, self.sleep, self.clock = (
            provider,
            max_retries,
            sleep,
            clock,
        )

    @staticmethod
    def _initial_result(
        request_id: str, masked: pii.Masked, provider: Provider | None
    ) -> TriageResult:
        """The result before any attempt: "unavailable" until a valid suggestion arrives."""
        name, model = (provider.name, provider.model) if provider else ("none", "none")
        error_kind = "not_configured" if provider is None else None
        return TriageResult(
            request_id=request_id,
            status="unavailable",
            suggestion=None,
            provider=name,
            model=model,
            prompt_version=PROMPT_VERSION,
            attempts=0,
            usage=Usage(),
            latency_ms=0,
            error_kind=error_kind,
            emails_masked=masked.emails,
            phones_masked=masked.phones,
        )

    @staticmethod
    def _repair_messages(
        messages: list[dict[str, str]], text: str, exc: ValueError
    ) -> list[dict[str, str]]:
        """Shows the model its invalid answer (cut to 2000 characters) and the reason."""
        return [
            *messages,
            {"role": "assistant", "content": text[:2000]},
            {
                "role": "user",
                "content": f"That answer {exc}. Answer again with JSON only, "
                "matching the schema exactly.",
            },
        ]

    def _backoff(self, error: ProviderError, failures: int) -> float:
        wait = error.retry_after if error.retry_after is not None else 0.5 * 2 ** (failures - 1)
        return min(wait, 10.0)

    def _retry_delay(self, error: ProviderError, failures: int) -> float | None:
        """Seconds to wait before the next attempt, or None when the error is final."""
        if not error.retryable or failures > self.max_retries:
            return None
        return self._backoff(error, failures)

    def suggest(self, title: str, description: str) -> TriageResult:
        request_id = uuid.uuid4().hex
        messages, masked = build_messages(title, description)
        provider = self.provider
        result = self._initial_result(request_id, masked, provider)
        if provider is None:
            self._log(result)
            return result

        started = self.clock()
        self._run_attempts(provider, messages, result)
        result.latency_ms = round((self.clock() - started) * 1000)
        self._log(result)
        return result

    def _run_attempts(
        self, provider: Provider, messages: list[dict[str, str]], result: TriageResult
    ) -> None:
        """Calls the provider until a valid suggestion, or until the retry rules say stop.
        Fills in `result`: status, suggestion, attempts, usage, model and error details."""
        transient_failures = 0
        while True:
            result.attempts += 1
            try:
                completion = provider.complete(
                    messages, json_schema=JSON_SCHEMA, max_tokens=MAX_TOKENS
                )
                result.usage += completion.usage
                result.model = completion.model or result.model
                result.suggestion = parse(completion.text)
                result.status, result.error_kind = "ok", None
                break
            except ValueError as exc:  # the model answered, but not with a valid suggestion
                result.invalid_outputs += 1
                result.error_kind = "invalid_output"
                result.raw_errors.append(str(exc)[:300])
                if result.invalid_outputs > 1:  # one repair only, shared with provider failures
                    break
                messages = self._repair_messages(messages, completion.text, exc)
            except ProviderError as exc:
                result.error_kind = exc.kind
                if exc.kind == "invalid_output":  # the provider rejected the model's JSON
                    result.invalid_outputs += 1
                    if result.invalid_outputs > 1:
                        break
                    continue
                transient_failures += 1
                delay = self._retry_delay(exc, transient_failures)
                if delay is None:
                    break
                self.sleep(delay)

    def _log(self, result: TriageResult) -> None:
        """Structured log line: identifiers, counts and timings only; never ticket text."""
        logger.info(
            "ai_triage %s",
            json.dumps(
                {
                    "request_id": result.request_id,
                    "provider": result.provider,
                    "model": result.model,
                    "prompt_version": result.prompt_version,
                    "status": result.status,
                    "error_kind": result.error_kind,
                    "attempts": result.attempts,
                    "invalid_outputs": result.invalid_outputs,
                    "input_tokens": result.usage.input_tokens,
                    "output_tokens": result.usage.output_tokens,
                    "latency_ms": result.latency_ms,
                    "emails_masked": result.emails_masked,
                    "phones_masked": result.phones_masked,
                }
            ),
        )
