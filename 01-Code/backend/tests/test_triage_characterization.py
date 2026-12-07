"""Day 16: characterization ("golden master") test for the AI triage module, written BEFORE the
refactor. Each scenario feeds a scripted sequence of model answers and provider errors to
TriageService and records everything observable: the result (except the random request id),
every message list sent to the provider, every backoff wait and the log line. The recording made
from the original code is stored in tests/data/triage_golden.json; the refactored code must
produce exactly the same recording.

Regenerate ONLY when a behaviour change is intended:  UPDATE_GOLDEN=1 uv run pytest -k golden
"""

import json
import logging
import os
from pathlib import Path

import pytest
from ai_fakes import VALID, FakeClock, FakeProvider

from ticket_api.ai.provider import ProviderError
from ticket_api.ai.triage import PROMPT, TriageService

GOLDEN = Path(__file__).parent / "data" / "triage_golden.json"
TITLE, TEXT = "VPN drops", "Call +44 20 7946 0958 or mail ben@example.com"


def err(kind: str, retryable: bool = True, retry_after: float | None = None) -> ProviderError:
    return ProviderError(kind, retryable=retryable, retry_after=retry_after)


SCENARIOS: dict[str, tuple[list, int]] = {  # name: (scripted outputs, max_retries)
    "valid first time": ([VALID], 2),
    "invalid then valid": (["oops", VALID], 2),
    "invalid twice": (["oops", "{}", VALID], 2),
    "provider schema failure then valid": ([err("invalid_output"), VALID], 2),
    "provider schema failure twice": ([err("invalid_output"), err("invalid_output"), VALID], 2),
    "model invalid then provider schema failure": (["oops", err("invalid_output"), VALID], 2),
    "provider schema failure then model invalid": ([err("invalid_output"), "oops", VALID], 2),
    "timeout then valid": ([err("timeout"), VALID], 2),
    "timeouts until retries run out": ([err("timeout")], 2),
    "timeouts with no retries allowed": ([err("timeout")], 0),
    "rate limit with retry-after": ([err("rate_limited", retry_after=3), VALID], 2),
    "rate limit with long retry-after": ([err("rate_limited", retry_after=600), VALID], 2),
    "unavailable then invalid then valid": ([err("unavailable"), "oops", VALID], 2),
    "invalid then timeout then valid": (["oops", err("timeout"), VALID], 2),
    "timeout, invalid twice": ([err("timeout"), "oops", "oops"], 2),
    "auth error": ([err("auth", retryable=False)], 2),
    "bad request": ([err("bad_request", retryable=False)], 2),
    "not retryable unavailable": ([err("unavailable", retryable=False)], 2),
    "very long invalid output is cut in the repair message": (["x" * 5000, VALID], 2),
    "no provider configured": ([], 2),
}


def record(name: str, caplog) -> dict:
    outputs, retries = SCENARIOS[name]
    provider = FakeProvider(outputs=outputs) if outputs else None
    waits: list[float] = []
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="ticket_api.ai"):
        result = TriageService(provider, max_retries=retries, sleep=waits.append, clock=FakeClock())
        result = result.suggest(TITLE, TEXT)
    [line] = [r.getMessage() for r in caplog.records if r.getMessage().startswith("ai_triage")]
    log = json.loads(line.removeprefix("ai_triage "))
    log.pop("request_id")
    calls = [
        [m if m["content"] != PROMPT else {**m, "content": "<system prompt>"} for m in call]
        for call in (provider.calls if provider else [])
    ]
    return {
        "status": result.status,
        "suggestion": result.suggestion.model_dump() if result.suggestion else None,
        "provider": result.provider,
        "model": result.model,
        "prompt_version": result.prompt_version,
        "attempts": result.attempts,
        "usage": [result.usage.input_tokens, result.usage.output_tokens],
        "latency_ms": result.latency_ms,
        "error_kind": result.error_kind,
        "masked": [result.emails_masked, result.phones_masked],
        "invalid_outputs": result.invalid_outputs,
        "raw_errors": result.raw_errors,
        "reply_sha256": result.reply_sha256,
        "request_id_length": len(result.request_id),
        "waits": waits,
        "calls": calls,
        "log": log,
    }


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_golden_triage_behaviour_is_unchanged(name, caplog):
    observed = record(name, caplog)
    if os.getenv("UPDATE_GOLDEN") == "1":
        golden = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
        golden[name] = observed
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(json.dumps(golden, indent=1, sort_keys=True) + "\n")
        pytest.skip("golden file updated")
    expected = json.loads(GOLDEN.read_text())[name]
    assert observed == expected


def test_golden_file_covers_every_scenario():
    assert set(json.loads(GOLDEN.read_text())) == set(SCENARIOS)
