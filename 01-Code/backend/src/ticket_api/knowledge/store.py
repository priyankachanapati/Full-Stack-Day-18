"""The vector store (ChromaDB, cosine distance) holding one vector per resolved or closed ticket.

Only searchable data is stored: the ticket id, the embedded text and three metadata fields used for
filtering
(requester_id for the employee rule, status, category). The database stays the source of truth:
every search
result is checked against it again before it is shown (see routers/knowledge.py)."""

import logging
from dataclasses import dataclass

import chromadb
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings

from ticket_api.knowledge.embeddings import Embedder

logger = logging.getLogger("ticket_api.knowledge")

RESOLVED_STATUSES = ("resolved", "closed")
COLLECTION = "resolved_tickets"


@dataclass(frozen=True)
class Entry:
    ticket_id: int
    title: str
    description: str
    requester_id: int
    status: str
    category: str


@dataclass(frozen=True)
class Match:
    ticket_id: int
    score: float  # cosine similarity, 1.0 = same direction


def document(title: str, description: str) -> str:
    """The text that is embedded: what a person writes when they open a ticket."""
    return f"{title.strip()}\n{description.strip()}"


class KnowledgeBase:
    def __init__(self, collection: Collection, embedder: Embedder) -> None:
        self.collection = collection
        self.embedder = embedder

    @classmethod
    def open(cls, client: chromadb.ClientAPI, embedder: Embedder, name: str = COLLECTION):
        collection = client.get_or_create_collection(
            name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )
        return cls(collection, embedder)

    @classmethod
    def persistent(cls, path: str, embedder: Embedder) -> "KnowledgeBase":
        client = chromadb.PersistentClient(path, settings=Settings(anonymized_telemetry=False))
        return cls.open(client, embedder)

    @property
    def model(self) -> str:
        return self.embedder.name

    def count(self) -> int:
        return self.collection.count()

    def ids(self) -> set[int]:
        return {int(i) for i in self.collection.get(include=[])["ids"]}

    def upsert(self, entries: list[Entry]) -> int:
        if not entries:
            return 0
        vectors = self.embedder.embed([document(e.title, e.description) for e in entries])
        self.collection.upsert(
            ids=[str(e.ticket_id) for e in entries],
            embeddings=vectors,
            documents=[document(e.title, e.description) for e in entries],
            metadatas=[
                {"requester_id": e.requester_id, "status": e.status, "category": e.category}
                for e in entries
            ],
        )
        return len(entries)

    def remove(self, ticket_ids: list[int]) -> None:
        if ticket_ids:
            self.collection.delete(ids=[str(i) for i in ticket_ids])

    def sync(self, entry: Entry) -> None:
        """Keeps one ticket's vector in line with its status: indexed while resolved or closed."""
        if entry.status in RESOLVED_STATUSES:
            self.upsert([entry])
        else:
            self.remove([entry.ticket_id])

    def embed_query(self, text: str) -> list[float]:
        return self.embedder.embed([text])[0]

    def nearest(
        self,
        vector: list[float],
        limit: int,
        requester_id: int | None = None,
        exclude_id: int | None = None,
    ) -> list[Match]:
        """Most similar first. requester_id limits the search to one employee's tickets."""
        where = {"requester_id": requester_id} if requester_id is not None else None
        available = self.count()
        if available == 0:
            return []
        wanted = min(limit + (exclude_id is not None), available)
        result = self.collection.query(
            query_embeddings=[vector], n_results=wanted, where=where, include=["distances"]
        )
        matches = [
            Match(int(i), round(1.0 - float(d), 4))
            for i, d in zip(result["ids"][0], result["distances"][0], strict=True)
            if int(i) != exclude_id
        ]
        return matches[:limit]


def safe_sync(knowledge: "KnowledgeBase | None", entry: Entry) -> None:
    """Runs after a status or text change (background task). A failure is logged and never undoes
    the change."""
    if knowledge is None:
        return
    try:
        knowledge.sync(entry)
    except Exception:  # the change is saved; POST /knowledge/reindex rebuilds the index
        logger.warning(
            "knowledge index update failed for ticket %s", entry.ticket_id, exc_info=True
        )
