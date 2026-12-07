"""SLA rules (specs/001-sla-tracking): due date and overdue state. The only place of these rules."""

from collections.abc import Iterable
from datetime import UTC, datetime, time, timedelta

SLA_HOURS = {"high": 24, "medium": 72, "low": 120}
ACTIVE_STATUSES = frozenset({"open", "in_progress"})
STATUSES = ("open", "in_progress", "resolved", "closed")
SATURDAY = 5


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("A time zone is required.")
    return moment.astimezone(UTC)


def due_at(priority: str, created_at: datetime) -> datetime:
    """Creation time plus the SLA hours, counting Monday to Friday in UTC."""
    if priority not in SLA_HOURS:
        raise ValueError(f"No SLA for priority {priority!r}.")
    current = _utc(created_at)
    remaining = timedelta(hours=SLA_HOURS[priority])
    while remaining > timedelta(0):
        next_day = datetime.combine(current.date() + timedelta(days=1), time(), UTC)
        if current.weekday() >= SATURDAY:
            current = next_day
            continue
        step = min(remaining, next_day - current)
        current += step
        remaining -= step
    return current


def is_overdue(status: str, priority: str, created_at: datetime, now: datetime) -> bool:
    current = _utc(now)
    return status in ACTIVE_STATUSES and current > due_at(priority, created_at)


def summarise(tickets: Iterable[tuple[str, str, datetime]], now: datetime) -> dict[str, int]:
    """Counts for (status, priority, created_at) rows."""
    counts = {"total": 0, **dict.fromkeys(STATUSES, 0), "overdue": 0}
    for status, priority, created_at in tickets:
        counts["total"] += 1
        counts[status] += 1
        counts["overdue"] += is_overdue(status, priority, created_at, now)
    return counts


def overdue_windows(now: datetime) -> dict[str, tuple[datetime, datetime]]:
    """Day 17: lets the database count most overdue tickets without computing every due date.

    For each priority (certain_before, possible_before): an active ticket created before
    certain_before is overdue for sure; one created at or after possible_before cannot be overdue
    yet; only the tickets in between need due_at(). Bounds: the due date is at least created + SLA
    hours (weekends only add time) and at most created + SLA hours + 48 h for the first weekend and
    for each further 120 business hours."""
    current = _utc(now)
    windows = {}
    for priority, hours in SLA_HOURS.items():
        sla = timedelta(hours=hours)
        longest = sla + timedelta(days=2) * (hours // 120 + 1)
        windows[priority] = (current - longest, current - sla)
    return windows
