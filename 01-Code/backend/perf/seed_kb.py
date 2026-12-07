"""Day 17: database for the knowledge-base load test: the 40 evaluation tickets plus 2,000 generated
resolved tickets (so the vector search has a realistic amount of work), one agent, one open ticket.

Usage: DATABASE_URL=... PERF_PASSWORD=... python perf/seed_kb.py   -> prints the open ticket id
"""

import json
import os
import random
from pathlib import Path

from ticket_api.database import SessionLocal
from ticket_api.models import Comment, Ticket, User
from ticket_api.security import hasher

THINGS = [
    "laptop",
    "VPN",
    "printer",
    "Outlook",
    "Teams",
    "monitor",
    "badge",
    "Wi-Fi",
    "keyboard",
    "phone",
]
PROBLEMS = [
    "does not start",
    "is very slow",
    "keeps disconnecting",
    "shows an error",
    "stopped working",
]
WHEN = ["since Monday", "after the update", "every morning", "in the meeting room", "at home"]


def main() -> None:
    rng = random.Random(17)
    corpus = json.loads(
        (Path(__file__).parents[1] / "eval/knowledge/resolved_tickets.json").read_text()
    )
    with SessionLocal() as db:
        agent = User(
            name="Perf Agent",
            email="perf-agent@example.com",
            role="agent",
            password_hash=hasher.hash(os.environ["PERF_PASSWORD"]),
        )
        db.add(agent)
        db.flush()
        for item in corpus["tickets"]:
            ticket = Ticket(
                title=item["title"],
                description=item["description"],
                status="resolved",
                requester_id=agent.id,
            )
            db.add(ticket)
            db.flush()
            db.add(Comment(ticket_id=ticket.id, author_id=agent.id, body=item["resolution"]))
        for i in range(2000):
            thing, problem, when = rng.choice(THINGS), rng.choice(PROBLEMS), rng.choice(WHEN)
            db.add(
                Ticket(
                    title=f"{thing} {problem} #{i}",
                    description=f"My {thing} {problem} {when}.",
                    status=rng.choice(["resolved", "closed"]),
                    requester_id=agent.id,
                )
            )
        open_ticket = Ticket(
            title="VPN keeps dropping during calls",
            description="Remote connection falls over in meetings.",
            requester_id=agent.id,
        )
        db.add(open_ticket)
        db.commit()
        print(open_ticket.id)


if __name__ == "__main__":
    main()
