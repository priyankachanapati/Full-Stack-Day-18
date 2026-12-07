"""One JSON object per log line, with the request id and the trace id.

Older log calls write "<event> {json}" (for example the Day 14 `ai_triage` line). The formatter
turns those into
`event` plus the fields, so every line can be queried the same way (`jq
'select(.event=="ai_triage")'`).
New calls pass `extra={"fields": {...}}`. Only identifiers, counts and timings are logged: never
passwords,
tokens, prompts, answers or ticket text.
"""

import json
import logging
import os
import re
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path

from ticket_api.observability.context import current_trace_ids, request_id_var

EVENT_LINE = re.compile(r"^([a-z_][a-z0-9_]*) (\{.*\})$", re.DOTALL)
_STANDARD = {
    "name",
    "msg",
    "args",
    "levelname",
    "levelno",
    "pathname",
    "filename",
    "module",
    "exc_info",
    "exc_text",
    "stack_info",
    "lineno",
    "funcName",
    "created",
    "msecs",
    "relativeCreated",
    "thread",
    "threadName",
    "processName",
    "process",
    "taskName",
    "message",
    "fields",
}


def _stamp_record_factory():
    """Request and trace ids are read when a record is CREATED (inside the request), not when a
    handler
    formats it later (test capture, buffered handlers)."""
    previous = logging.getLogRecordFactory()
    if getattr(previous, "ticket_api_stamp", False):
        return

    def factory(*args, **kwargs) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        record.request_id = request_id_var.get()
        record.trace_id, record.span_id = current_trace_ids()
        return record

    factory.ticket_api_stamp = True  # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)


_stamp_record_factory()


def _frames(error: BaseException) -> list[str]:
    """`file:line in function` for the last frames: no source lines, values or full paths."""
    return [
        f"{Path(frame.filename).name}:{frame.lineno} in {frame.name}"
        for frame in traceback.extract_tb(error.__traceback__)[-15:]
    ]


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
        }
        message = record.getMessage()
        match = EVENT_LINE.match(message)
        fields = getattr(record, "fields", None)
        if match:
            try:
                parsed = json.loads(match.group(2))
            except ValueError:
                parsed = None
            if isinstance(parsed, dict):
                entry["event"] = match.group(1)
                entry.update(parsed)
            else:
                entry["message"] = message
        elif isinstance(fields, dict):
            entry["event"] = message
            entry.update(fields)
        else:
            entry["message"] = message
        entry["request_id"] = getattr(record, "request_id", None)
        trace_id, span_id = getattr(record, "trace_id", None), getattr(record, "span_id", None)
        if trace_id:
            entry["trace_id"], entry["span_id"] = trace_id, span_id
        if record.exc_info and record.exc_info[1] is not None:
            # Type and stack frames only: the message of a database error can contain SQL
            # parameters.
            error = record.exc_info[1]
            entry["error_type"] = type(error).__name__
            entry["stack"] = _frames(error)
        return json.dumps(entry, default=str)


def configure() -> None:
    """JSON lines on stdout for the app's loggers (`ticket_api*`). LOG_FORMAT=text keeps plain
    lines;
    AI_LOG_FILE (Day 14) still copies the AI lines to a file."""
    formatter: logging.Formatter = (
        logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        if os.getenv("LOG_FORMAT", "json") == "text"
        else JsonFormatter()
    )
    root = logging.getLogger("ticket_api")
    root.setLevel(os.getenv("LOG_LEVEL", "INFO").upper())
    if not any(getattr(h, "ticket_api_handler", False) for h in root.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.ticket_api_handler = True  # type: ignore[attr-defined]
        root.addHandler(handler)
    for handler in root.handlers:
        if getattr(handler, "ticket_api_handler", False):
            handler.setFormatter(formatter)
    path = os.getenv("AI_LOG_FILE")
    ai = logging.getLogger("ticket_api.ai")
    if path and not any(isinstance(h, logging.FileHandler) for h in ai.handlers):
        file = logging.FileHandler(path, encoding="utf-8")
        file.setFormatter(formatter)
        ai.addHandler(file)
