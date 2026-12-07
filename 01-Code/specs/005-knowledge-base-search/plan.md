# Plan 005 – implementation plan

## Architecture
```
React (TicketDetailPage → SimilarTickets, KnowledgePage)
   │  GET /tickets/{id}/similar · GET /knowledge/search · POST /knowledge/reindex
FastAPI routers/knowledge.py ── AsyncAccessibleTicket / AsyncCurrentUser (async SQLAlchemy, aiosqlite)
   │ run_in_threadpool                         │ async
knowledge/store.py KnowledgeBase ──► ChromaDB  │ SQLite: re-read tickets with visible_to,
knowledge/embeddings.py MiniLmEmbedder (ONNX)  │ latest agent comment = resolution
routers/tickets.py PATCH /status ── BackgroundTasks → KnowledgeBase.sync (upsert / remove)
```

## Steps
1. `knowledge/embeddings.py`: `Embedder` protocol, `MiniLmEmbedder` (lazy model load).
2. `knowledge/store.py`: `KnowledgeBase` (`upsert`, `remove`, `sync`, `embed_query`, `nearest`, `ids`), `Entry`,
   `Match`, `document()`, `safe_sync()`.
3. `dependencies.get_knowledge_base()` (cached; `KNOWLEDGE_DIR`, `KNOWLEDGE_ENABLED`).
4. Index on status change and on text edits of resolved tickets (background task).
5. `routers/knowledge.py`: similar, search, reindex; Server-Timing header (embed, search, db).
6. Schemas `SimilarTicket`, `SimilarTickets`, `KnowledgeReindex`; contract `docs/openapi-spec.json`; export.
7. Tests: fake embedder (`tests/kb_fakes.py`), store unit tests, API tests (ranking, exclusion, employee filter,
   stale entries, 401/403/404/422/503, reindex, background indexing), authorization matrix.
8. Frontend: types, `knowledgeService.ts`, `SimilarTickets` on the detail page, `KnowledgePage` (`#/knowledge`),
   Vitest tests; Playwright flow (resolve a ticket → suggestion appears on a new similar ticket).
9. Evaluation script with the real model on the 40-ticket corpus; judgement sheet.
10. Latency: `hey` on both endpoints (p95), profile with Server-Timing and cProfile.

## Risks
| Risk | Mitigation |
|---|---|
| Model download needs the internet once | documented; tests never need it; 503 if missing |
| Stale index (reopened or deleted ticket) | DB re-check on every search; reindex endpoint |
| Employee sees another person's ticket | filter in Chroma and again with `visible_to`; tests |
| Embedding blocks the event loop | `run_in_threadpool` |
| Small model misses paraphrases | measured with 10 queries; model is replaceable |
