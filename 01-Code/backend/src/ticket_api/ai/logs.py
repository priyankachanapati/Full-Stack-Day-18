"""Makes the `ticket_api.ai` log lines visible under uvicorn and, optionally, in a file.

Day 18: the app no longer calls this; `ticket_api.observability.logs.configure` writes all app logs
as JSON lines
(and still honours AI_LOG_FILE). Kept unchanged for scripts and its existing test."""

import logging
import os

FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def configure() -> None:
    logger = logging.getLogger("ticket_api.ai")
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return
    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(FORMAT))
    logger.addHandler(console)
    path = os.getenv("AI_LOG_FILE")
    if path:
        file = logging.FileHandler(path, encoding="utf-8")
        file.setFormatter(logging.Formatter(FORMAT))
        logger.addHandler(file)
