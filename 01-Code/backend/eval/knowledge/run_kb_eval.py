"""Day 17 retrieval evaluation: the 40-ticket corpus and 10 queries through the REAL API with the
REAL model.

Usage (in backend/):  PYTHONPATH=src uv run python eval/knowledge/run_kb_eval.py <out-dir>
Everything lives in a temporary folder (database from the migrations, ChromaDB). Writes
<out-dir>/results.json and <out-dir>/top3.md (the top 3 per query with area and score). The
automatic area check is only a help; the relevance judgement is made by reading the suggestions
(evaluation-sheet.md).
"""

import json
import os
import secrets
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent


def main(out: Path) -> None:
    tmp = Path(tempfile.mkdtemp(prefix="kb-eval-"))
    os.environ.update(
        DATABASE_URL=f"sqlite:///{tmp}/eval.db",
        JWT_SECRET=secrets.token_hex(32),
        KNOWLEDGE_DIR=str(tmp / "chroma"),
    )
    from alembic import command
    from alembic.config import Config
    from fastapi.testclient import TestClient

    from ticket_api import security
    from ticket_api.database import SessionLocal
    from ticket_api.main import app
    from ticket_api.models import Comment, Ticket, User

    config = Config(str(HERE.parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(HERE.parents[1] / "migrations"))
    command.upgrade(config, "head")

    corpus = json.loads((HERE / "resolved_tickets.json").read_text())["tickets"]
    queries = json.loads((HERE / "queries.json").read_text())["queries"]
    with SessionLocal() as db:
        unused = security.hasher.hash(secrets.token_hex(16))
        agent = User(
            name="Eval Agent", email="eval-agent@example.com", role="agent", password_hash=unused
        )
        people = [
            User(
                name=f"Eval Employee {i}",
                email=f"eval-{i}@example.com",
                role="employee",
                password_hash=unused,
            )
            for i in range(4)
        ]
        db.add_all([agent, *people])
        db.flush()
        by_id = {}
        for i, item in enumerate(corpus):
            ticket = Ticket(
                title=item["title"],
                description=item["description"],
                category=item["category"],
                status="closed" if i % 3 == 0 else "resolved",
                requester_id=people[i % 4].id,
            )
            db.add(ticket)
            db.flush()
            db.add(Comment(ticket_id=ticket.id, author_id=agent.id, body=item["resolution"]))
            by_id[ticket.id] = item
        db.commit()
        headers = {"Authorization": f"Bearer {security.create_token(agent.id)}"}

    with TestClient(app) as client:
        reindex = client.post("/knowledge/reindex", headers=headers)
        assert reindex.status_code == 200, reindex.text
        client.get("/knowledge/search", params={"q": "warm up the model"}, headers=headers)
        results = []
        for query in queries:
            started = time.perf_counter()
            response = client.get(
                "/knowledge/search", params={"q": query["text"], "limit": 3}, headers=headers
            )
            elapsed = (time.perf_counter() - started) * 1000
            assert response.status_code == 200, response.text
            items = response.json()["items"]
            top = [
                {
                    "rank": n + 1,
                    "ticket_id": it["ticket_id"],
                    "key": by_id[it["ticket_id"]]["key"],
                    "area": by_id[it["ticket_id"]]["area"],
                    "title": it["title"],
                    "score": it["score"],
                    "resolution": it["resolution"],
                }
                for n, it in enumerate(items)
            ]
            results.append(
                {
                    **query,
                    "top3": top,
                    "top1_area_match": top[0]["area"] in query["relevant_areas"],
                    "any_top3_area_match": any(t["area"] in query["relevant_areas"] for t in top),
                    "latency_ms": round(elapsed, 1),
                    "server_timing": response.headers["Server-Timing"],
                }
            )
        model = response.json()["model"]

    out.mkdir(parents=True, exist_ok=True)
    summary = {
        "model": model,
        "indexed": reindex.json()["indexed"],
        "queries": len(results),
        "top1_area_matches": sum(r["top1_area_match"] for r in results),
        "top3_area_matches": sum(r["any_top3_area_match"] for r in results),
        "median_latency_ms": statistics.median(r["latency_ms"] for r in results),
    }
    (out / "results.json").write_text(
        json.dumps({"summary": summary, "results": results}, indent=2) + "\n"
    )
    lines = [f"# Top 3 per query ({model}, {summary['indexed']} tickets indexed)", ""]
    for r in results:
        lines += [
            f'## {r["id"]}: "{r["text"]}" (relevant area: {", ".join(r["relevant_areas"])})',
            "",
        ]
        lines += ["| # | Ticket | Area | Score | Resolution |", "|---|---|---|---|---|"]
        lines += [
            f"| {t['rank']} | {t['title']} | {t['area']} | {t['score']:.3f} | {t['resolution']} |"
            for t in r["top3"]
        ]
        lines += [
            "",
            f"Automatic area check: top-1 {'yes' if r['top1_area_match'] else 'no'}, "
            f"in top 3 {'yes' if r['any_top3_area_match'] else 'no'}. Latency {r['latency_ms']} ms "
            f"({r['server_timing']}).",
            "",
        ]
    (out / "top3.md").write_text("\n".join(lines))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
