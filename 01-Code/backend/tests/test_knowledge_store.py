"""Day 17: the vector store wrapper (ChromaDB in memory, deterministic test embedder)."""

import pytest
from kb_fakes import BrokenEmbedder, HashingEmbedder, memory_knowledge_base

from ticket_api.knowledge import embeddings
from ticket_api.knowledge.store import Entry, document, safe_sync


def entry(ticket_id, title, description="", requester=1, status="resolved", category="other"):
    return Entry(ticket_id, title, description, requester, status, category)


@pytest.fixture
def kb():
    return memory_knowledge_base()


def test_document_is_title_and_description():
    assert document("  VPN drops ", "Every hour. ") == "VPN drops\nEvery hour."


def test_upsert_embeds_every_ticket_once_and_stores_metadata(kb):
    kb.upsert([entry(1, "VPN drops", requester=7, category="network"), entry(2, "Printer jams")])
    assert kb.count() == 2 and kb.ids() == {1, 2}
    assert kb.embedder.calls == [["VPN drops\n", "Printer jams\n"]]
    stored = kb.collection.get(ids=["1"], include=["metadatas", "documents"])
    assert stored["metadatas"][0] == {
        "requester_id": 7,
        "status": "resolved",
        "category": "network",
    }


def test_nearest_ranks_by_similarity_with_scores_between_0_and_1(kb):
    kb.upsert(
        [
            entry(1, "VPN connection drops every hour", "remote vpn disconnects"),
            entry(2, "Printer paper jam on floor two"),
            entry(3, "Outlook password reset"),
        ]
    )
    matches = kb.nearest(kb.embed_query("vpn disconnects during calls"), limit=3)
    assert [m.ticket_id for m in matches][0] == 1
    scores = [m.score for m in matches]
    assert scores == sorted(scores, reverse=True) and all(0 <= s <= 1 for s in scores)


def test_nearest_limits_excludes_and_filters_by_requester(kb):
    kb.upsert([entry(i, f"laptop battery problem {i}", requester=i % 2) for i in range(1, 7)])
    vector = kb.embed_query("laptop battery problem")
    assert len(kb.nearest(vector, limit=3)) == 3
    assert 4 not in [m.ticket_id for m in kb.nearest(vector, limit=6, exclude_id=4)]
    assert len(kb.nearest(vector, limit=6, exclude_id=4)) == 5
    mine = kb.nearest(vector, limit=6, requester_id=1)
    assert {m.ticket_id for m in mine} == {1, 3, 5}


def test_empty_index_gives_no_matches(kb):
    assert kb.nearest(kb.embed_query("anything"), limit=3) == []


def test_sync_adds_resolved_and_removes_reopened_tickets(kb):
    kb.sync(entry(5, "Monitor flickers", status="closed"))
    assert kb.ids() == {5}
    kb.sync(entry(5, "Monitor flickers", status="open"))
    assert kb.ids() == set()


def test_safe_sync_never_raises(caplog):
    broken = memory_knowledge_base(BrokenEmbedder())
    safe_sync(broken, entry(1, "x"))  # logged, not raised
    safe_sync(None, entry(1, "x"))  # knowledge base switched off
    assert "knowledge index update failed for ticket 1" in caplog.text


def test_upsert_and_remove_of_nothing_do_nothing(kb):
    assert kb.upsert([]) == 0
    kb.remove([])
    assert kb.count() == 0 and kb.embedder.calls == []


def test_real_embedder_is_lazy_and_named():
    """The real model is only loaded on the first embed() call (never in the test suite)."""
    real = embeddings.MiniLmEmbedder()
    assert real.name == "all-MiniLM-L6-v2" and real._function is None


def test_hashing_embedder_is_deterministic():
    one, two = HashingEmbedder().embed(["Printer jams"]), HashingEmbedder().embed(["printer JAMS"])
    assert one == two


def test_knowledge_base_factory(monkeypatch, tmp_path):
    """get_knowledge_base(): off with KNOWLEDGE_ENABLED=0, a persistent store in KNOWLEDGE_DIR, None
    (logged) when the folder cannot be used. The model itself is not loaded here."""
    from ticket_api import dependencies

    try:
        monkeypatch.setenv("KNOWLEDGE_ENABLED", "0")
        dependencies.get_knowledge_base.cache_clear()
        assert dependencies.get_knowledge_base() is None

        monkeypatch.setenv("KNOWLEDGE_ENABLED", "1")
        monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_path / "kb"))
        dependencies.get_knowledge_base.cache_clear()
        opened = dependencies.get_knowledge_base()
        assert opened.model == "all-MiniLM-L6-v2" and opened.count() == 0
        assert (tmp_path / "kb").is_dir()

        (tmp_path / "file").write_text("not a folder")
        monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_path / "file"))
        dependencies.get_knowledge_base.cache_clear()
        assert dependencies.get_knowledge_base() is None
    finally:
        dependencies.get_knowledge_base.cache_clear()
