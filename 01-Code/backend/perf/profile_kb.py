"""Day 17: cProfile of 50 knowledge searches (embedding + vector search) on the evaluation corpus.

Usage: PYTHONPATH=src uv run python perf/profile_kb.py > out.txt
"""

import cProfile
import json
import pstats
import tempfile
from pathlib import Path

import chromadb
from chromadb.config import Settings

from ticket_api.knowledge.embeddings import MiniLmEmbedder
from ticket_api.knowledge.store import Entry, KnowledgeBase

corpus = json.loads(
    (Path(__file__).parents[1] / "eval/knowledge/resolved_tickets.json").read_text()
)
client = chromadb.PersistentClient(
    tempfile.mkdtemp(), settings=Settings(anonymized_telemetry=False)
)
kb = KnowledgeBase.open(client, MiniLmEmbedder())
kb.upsert(
    [
        Entry(i, t["title"], t["description"], 1, "resolved", t["category"])
        for i, t in enumerate(corpus["tickets"], 1)
    ]
)
kb.nearest(kb.embed_query("warm up"), 3)

profile = cProfile.Profile()
profile.enable()
for _ in range(50):
    kb.nearest(kb.embed_query("my remote access keeps cutting out"), 3)
profile.disable()
stats = pstats.Stats(profile).sort_stats("cumulative")
stats.print_stats(15)
