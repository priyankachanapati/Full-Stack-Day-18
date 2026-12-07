"""Day 17: a deterministic stand-in for the embedding model, so knowledge-base tests run offline
and fast.

Words are hashed into a fixed-size bag-of-words vector (normalised), so texts that share words are
close and unrelated texts are far apart. That is enough to test ranking, filtering and the API; the
real model's retrieval quality is measured separately (eval/knowledge, 10 judged queries)."""

import hashlib
import math
import re
import uuid

import chromadb
from chromadb.config import Settings

from ticket_api.knowledge.store import KnowledgeBase

DIMENSIONS = 256
STOP = {"the", "a", "an", "is", "on", "my", "to", "and", "of", "in", "it", "not", "does", "for"}
_client = None


class HashingEmbedder:
    name = "test-hashing-embedder"

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self._vector(text) for text in texts]

    @staticmethod
    def _vector(text: str) -> list[float]:
        vector = [0.0] * DIMENSIONS
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            if word not in STOP:
                vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1.0
        norm = math.sqrt(sum(x * x for x in vector)) or 1.0
        return [x / norm for x in vector]


class BrokenEmbedder:
    name = "broken"

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("model files missing")


def memory_knowledge_base(embedder=None) -> KnowledgeBase:
    """A new, empty collection in an in-memory Chroma client (shared by all tests in the run)."""
    global _client
    if _client is None:
        _client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    name = f"kb_{uuid.uuid4().hex}"
    return KnowledgeBase.open(_client, embedder or HashingEmbedder(), name=name)
