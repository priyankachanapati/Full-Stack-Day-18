"""Day 18: configuration is checked once at startup, so a missing or wrong setting stops the
container with a
clear message instead of failing on the first request. Values are never printed, only the names."""

import os
from collections.abc import Mapping

from ticket_api.security import MINIMUM_SECRET_LENGTH

DATABASE_SCHEMES = ("sqlite", "sqlite+aiosqlite", "postgresql", "postgres", "postgresql+psycopg")


class ConfigError(RuntimeError):
    pass


def _number(env: Mapping[str, str], name: str, low: float, high: float) -> str | None:
    value = env.get(name)
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except ValueError:
        return f"{name} must be a number"
    return None if low <= number <= high else f"{name} must be between {low:g} and {high:g}"


def problems(env: Mapping[str, str] | None = None) -> list[str]:
    env = os.environ if env is None else env
    found = []
    if len(env.get("JWT_SECRET", "")) < MINIMUM_SECRET_LENGTH:
        found.append(f"JWT_SECRET is missing or shorter than {MINIMUM_SECRET_LENGTH} characters")
    url = env.get("DATABASE_URL", "")
    if url and url.split("://", 1)[0] not in DATABASE_SCHEMES:
        found.append("DATABASE_URL must start with sqlite:// or postgresql://")
    for name, low, high in (
        ("ACCESS_TOKEN_MINUTES", 1, 1440),
        ("AI_TIMEOUT_SECONDS", 1, 120),
        ("AI_MAX_RETRIES", 0, 5),
        ("HEALTH_TIMEOUT_SECONDS", 0.1, 30),
    ):
        problem = _number(env, name, low, high)
        if problem:
            found.append(problem)
    return found


def validate() -> None:
    found = problems()
    if found:
        raise ConfigError("Invalid configuration: " + "; ".join(found) + ". See .env.example.")
