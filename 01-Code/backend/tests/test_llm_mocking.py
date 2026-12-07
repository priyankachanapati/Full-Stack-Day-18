"""Day 16: the LLM is mocked in every automated test. This file proves it and tests the triage
route end to end through the REAL Groq provider class and Groq SDK, with only the HTTP answers
scripted (httpx.MockTransport). Nothing here can reach a real provider: the autouse
`no_external_network` fixture blocks lookups and connections to outside hosts."""

import json
import logging
import os

import httpx
import pytest
from ai_fakes import SUGGESTION, VALID, FakeProvider

from ticket_api.ai.provider import GroqProvider, ProviderError, build_provider
from ticket_api.ai.settings import AiSettings
from ticket_api.ai.triage import TriageService
from ticket_api.main import app, get_provider, get_triage_service
from ticket_api.models import Ticket, TriageLog

SETTINGS = AiSettings(
    provider="groq", model="openai/gpt-oss-20b", timeout_seconds=2, max_retries=0, base_url=None
)


def body(text: str, prompt_tokens: int = 410, completion_tokens: int = 62) -> dict:
    return {
        "id": "c1",
        "object": "chat.completion",
        "created": 1,
        "model": "openai/gpt-oss-20b",
        "choices": [
            {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("timed out", request=request)


SCHEMA_REJECTED = httpx.Response(
    400, json={"error": {"code": "json_validate_failed", "message": "output did not match"}}
)


class ScriptedHttp:
    """Answers each request with the next scripted response and records what was sent."""

    def __init__(self, *steps) -> None:
        self.steps, self.requests = list(steps), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        step = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        return step(request) if callable(step) else step


@pytest.fixture
def ticket(db, people) -> Ticket:
    item = Ticket(
        title="Laptop does not start",
        description="Mail asha@example.com, power light blinks.",
        requester_id=people["owner"]["id"],
    )
    db.add(item)
    db.commit()
    return item


@pytest.fixture
def groq_over(anonymous, people):
    """Installs a real GroqProvider whose HTTP layer is the given script; records the backoff
    waits instead of sleeping. Returns the agent-authenticated client and the wait list."""
    waits: list[float] = []

    def install(http: ScriptedHttp):
        client = httpx.Client(transport=httpx.MockTransport(http))
        provider = GroqProvider(SETTINGS, "test-key-not-real", http_client=client)
        app.dependency_overrides[get_triage_service] = lambda: TriageService(
            provider, max_retries=2, sleep=waits.append
        )
        anonymous.headers.update(people["agent"]["headers"])
        return anonymous, waits

    return install


def run_triage(client, ticket) -> dict:
    response = client.post(f"/tickets/{ticket.id}/triage")
    assert response.status_code == 200, response.text
    return response.json()


# --- proof that no real provider is used ---------------------------------------------------------


def test_tests_run_without_a_key_so_no_real_provider_is_built():
    assert "GROQ_API_KEY" not in os.environ
    assert build_provider() is None


def test_the_api_under_test_uses_the_fake_provider(anonymous, provider):
    assert isinstance(app.dependency_overrides[get_provider](), FakeProvider)
    assert app.dependency_overrides[get_provider]() is provider


def test_an_accidental_real_groq_call_is_blocked_before_it_leaves_the_machine(
    no_external_network,
):
    real = GroqProvider(SETTINGS, "not-a-real-key")  # real SDK, real HTTP client
    with pytest.raises(ProviderError) as error:
        real.complete([{"role": "user", "content": "hi"}], json_schema=None, max_tokens=5)
    assert error.value.kind == "unavailable"
    assert any("api.groq.com" in attempt for attempt in no_external_network)


# --- the triage route over the real provider class, HTTP scripted ------------------------------


def test_successful_structured_output(groq_over, db, ticket, caplog):
    caplog.set_level(logging.INFO, logger="ticket_api.ai")
    http = ScriptedHttp(httpx.Response(200, json=body(VALID)))
    client, waits = groq_over(http)
    result = run_triage(client, ticket)
    assert result["status"] == "ok" and result["suggestion"] == SUGGESTION
    assert result["usage"] == {"input_tokens": 410, "output_tokens": 62}
    assert (result["attempts"], result["provider"], waits) == (1, "groq", [])
    sent = http.requests[0]
    assert sent["response_format"]["json_schema"]["name"] == "ticket_triage"
    assert "asha@example.com" not in json.dumps(sent) and "[EMAIL]" in json.dumps(sent)
    log = db.query(TriageLog).one()
    assert (log.status, log.input_tokens, log.output_tokens, log.attempts) == ("ok", 410, 62, 1)
    assert log.latency_ms >= 0 and log.suggested_category == SUGGESTION["category"]
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("ai_triage"))
    assert '"input_tokens": 410' in line and '"latency_ms"' in line


def test_invalid_json_is_repaired_once(groq_over, ticket):
    http = ScriptedHttp(
        httpx.Response(200, json=body("Sure! Here is JSON")), httpx.Response(200, json=body(VALID))
    )
    client, _ = groq_over(http)
    result = run_triage(client, ticket)
    assert (result["status"], result["attempts"]) == ("ok", 2)
    assert result["usage"] == {"input_tokens": 820, "output_tokens": 124}  # both calls counted
    repair = http.requests[1]["messages"]
    assert repair[-2] == {"role": "assistant", "content": "Sure! Here is JSON"}
    assert "not valid JSON" in repair[-1]["content"]


def test_output_rejected_by_the_provider_twice_falls_back_to_manual_triage(groq_over, db, ticket):
    client, waits = groq_over(ScriptedHttp(SCHEMA_REJECTED))
    result = run_triage(client, ticket)
    assert (result["status"], result["suggestion"], result["attempts"]) == (
        "unavailable",
        None,
        2,
    )
    assert "manual" in result["message"].lower() and waits == []
    db.refresh(ticket)
    assert (ticket.category, ticket.priority) == ("other", "medium")  # nothing applied
    assert db.query(TriageLog).one().error_kind == "invalid_output"


def test_timeouts_are_retried_with_backoff_then_fall_back(groq_over, db, ticket):
    client, waits = groq_over(ScriptedHttp(timeout))
    result = run_triage(client, ticket)
    assert (result["status"], result["attempts"]) == ("unavailable", 3)
    assert waits == [0.5, 1.0]
    assert db.query(TriageLog).one().error_kind == "timeout"


def test_rate_limit_honours_retry_after_then_succeeds(groq_over, ticket):
    limited = httpx.Response(429, headers={"retry-after": "2"}, json={"error": {"message": "x"}})
    client, waits = groq_over(ScriptedHttp(limited, httpx.Response(200, json=body(VALID))))
    result = run_triage(client, ticket)
    assert (result["status"], result["attempts"], waits) == ("ok", 2, [2.0])


@pytest.mark.parametrize(
    ("response", "kind", "attempts"),
    [
        (httpx.Response(500, json={"error": {"message": "boom"}}), "unavailable", 3),
        (httpx.Response(401, json={"error": {"message": "bad key"}}), "auth", 1),
        (httpx.Response(400, json={"error": {"message": "bad request"}}), "bad_request", 1),
    ],
)
def test_provider_errors_give_manual_triage_without_details(
    groq_over, db, ticket, response, kind, attempts
):
    client, _ = groq_over(ScriptedHttp(response))
    reply = client.post(f"/tickets/{ticket.id}/triage")
    assert reply.status_code == 200  # the agent can still triage by hand
    result = reply.json()
    assert (result["status"], result["suggestion"], result["attempts"]) == (
        "unavailable",
        None,
        attempts,
    )
    assert "boom" not in reply.text and "bad key" not in reply.text
    assert db.query(TriageLog).one().error_kind == kind
