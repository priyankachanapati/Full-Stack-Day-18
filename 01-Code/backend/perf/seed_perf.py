"""Day 17: synthetic data for the performance measurements (never the development database).

Usage: DATABASE_URL=sqlite:///<tmp>/perf.db PERF_PASSWORD=... uv run python perf/seed_perf.py
Creates 400 employees, 1 agent (perf-agent@example.com), 5,000 tickets spread over the employees and
2,000 comments, 60 of them (by 60 different authors) on the newest ticket.
Fixed random seed: the same data every run.
"""

import os
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from ticket_api.database import SessionLocal
from ticket_api.models import Comment, Ticket, User
from ticket_api.security import hasher

STATUSES = ["open", "in_progress", "resolved", "closed"]
PRIORITIES = ["low", "medium", "high"]
CATEGORIES = ["hardware", "software", "network", "access", "other"]


def main() -> None:
    password = os.environ["PERF_PASSWORD"]
    rng = random.Random(17)
    start = datetime(2026, 11, 1, tzinfo=UTC)
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)):
            raise SystemExit("Database already has users; use a new file.")
        password_hash = hasher.hash(password)
        users = [
            User(
                name=f"Employee {i:03}",
                email=f"perf-{i:03}@example.com",
                role="employee",
                password_hash=password_hash,
            )
            for i in range(400)
        ]
        agent = User(
            name="Perf Agent",
            email="perf-agent@example.com",
            role="agent",
            password_hash=password_hash,
        )
        db.add_all([*users, agent])
        db.flush()
        tickets = []
        for i in range(5000):
            created = start + timedelta(minutes=7 * i)
            tickets.append(
                Ticket(
                    title=f"Synthetic ticket {i:04}",
                    description="Generated for load testing.",
                    status=rng.choice(STATUSES),
                    priority=rng.choice(PRIORITIES),
                    category=rng.choice(CATEGORIES),
                    requester_id=users[i % 400].id,
                    created_at=created,
                    updated_at=created,
                )
            )
        db.add_all(tickets)
        db.flush()
        first = max(t.id for t in tickets)  # newest ticket: first in the default list order
        comments = [
            Comment(ticket_id=first, author_id=users[i].id, body=f"Note {i}") for i in range(60)
        ]
        comments += [
            Comment(
                ticket_id=rng.choice(tickets).id, author_id=rng.choice(users).id, body="Follow-up"
            )
            for _ in range(1940)
        ]
        db.add_all(comments)
        db.commit()
        print(f"Seeded 401 users, 5000 tickets, 2000 comments; ticket with 60 comments: {first}")


if __name__ == "__main__":
    main()
