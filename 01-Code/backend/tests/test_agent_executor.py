"""Day 16: failure paths of the approved-write executor (found as a coverage gap: 62%).
The MCP server is replaced by small fakes, so each failure can be produced on purpose."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from agent_fakes import settings

from ticket_api.agent import executor

ACTION = SimpleNamespace(id="a" * 32, trace_id="t" * 32, ticket_id=7, body="Any news?")


def result(text: str | None, is_error: bool) -> SimpleNamespace:
    content = [SimpleNamespace(text=text)] if text is not None else []
    return SimpleNamespace(content=content, is_error=is_error)


def fake_server(reply=None, start_error: Exception | None = None, calls: list | None = None):
    @asynccontextmanager
    async def server(db, user, trace_id, config, source):
        if start_error is not None:
            raise start_error
        recorded = calls if calls is not None else []

        async def call_tool(name, arguments):
            recorded.append((source, trace_id, name, arguments))
            return reply

        yield SimpleNamespace(call_tool=call_tool)

    return server


def run(monkeypatch, server) -> tuple:
    monkeypatch.setattr(executor, "mcp_server", server)
    return asyncio.run(executor.execute(None, None, ACTION, settings()))


def test_successful_write_returns_the_comment_id(monkeypatch):
    calls: list = []
    server = fake_server(result('{"written": true, "comment_id": 12}', False), calls=calls)
    assert run(monkeypatch, server) == (True, 12, "The comment was added to the ticket.")
    assert calls == [
        (
            "app-approval",
            "t" * 32,
            "add_comment",
            {"ticket_id": 7, "body": "Any news?", "approval_id": "a" * 32},
        )
    ]


@pytest.mark.parametrize("error", [TimeoutError(), OSError("cannot start"), RuntimeError()])
def test_server_that_cannot_start_writes_nothing_and_names_only_the_error_type(monkeypatch, error):
    written, comment_id, message = run(monkeypatch, fake_server(start_error=error))
    assert (written, comment_id) == (False, None)
    assert message == f"The comment could not be added ({type(error).__name__})."
    assert "cannot start" not in message


@pytest.mark.parametrize(
    ("text", "detail"),
    [
        (
            'Error executing tool add_comment: {"status": "denied", "error": "Not approved"}',
            "Not approved",
        ),
        ("Error executing tool add_comment: {not json", "refused"),
        ('{"status": "denied"}', "refused"),  # no error field
        (None, "refused"),  # no content at all
    ],
)
def test_refused_write_reports_the_tools_reason(monkeypatch, text, detail):
    written, comment_id, message = run(monkeypatch, fake_server(result(text, True)))
    assert (written, comment_id) == (False, None)
    assert message == f"The comment was not added: {detail}"
