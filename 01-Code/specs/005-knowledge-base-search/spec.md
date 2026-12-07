# Spec 005 – Suggest similar resolved tickets (Mini-Project 2, Day 17 / FS09)

Status: implemented on branch `001-debugging-performance-kb-search`; evaluation and latency results in
`03-Evidence/60-knowledge-base/`. Learner review of the relevance judgements: pending.

## Problem
Agents solve the same problems again and again (VPN drops, printer jams, locked accounts). The answer is usually
already written in an older resolved ticket, but nobody can find it by keyword because people describe the same
problem in different words ("VPN keeps dropping" vs "remote connection disconnects every few minutes").

## Users and stories
1. As an **agent** opening a ticket, I see the 3 most similar resolved tickets with a similarity score and the
   resolution note, so I can reuse the fix.
2. As an agent, I can type a problem description and search the resolved tickets (knowledge search page).
3. As an **employee**, I get the same suggestions, but only from **my own** resolved tickets (the existing
   visibility rule: employees never see other people's tickets).
4. As an agent, I can rebuild the index from the database (after an import or a model change).

## Functional requirements
| Id | Requirement |
|---|---|
| FR-1 | A ticket enters the knowledge base when its status becomes `resolved` or `closed`, and leaves it when it is reopened. Text edits of a resolved ticket update its entry. |
| FR-2 | Embedded text = title + description (what people type when they open a ticket). |
| FR-3 | Vectors are stored in ChromaDB (persistent folder `KNOWLEDGE_DIR`, cosine distance) with the metadata `requester_id`, `status`, `category`. |
| FR-4 | `GET /tickets/{ticket_id}/similar?limit=3` – the most similar resolved/closed tickets for an accessible ticket, never the ticket itself. |
| FR-5 | `GET /knowledge/search?q=…&limit=3` – free-text search (q: 3–500 characters). |
| FR-6 | Each suggestion: `ticket_id`, `title`, `status`, `priority`, `category`, `score` (cosine similarity 0–1, higher = closer), `resolution` (latest agent comment, max 280 characters, or null). The response names the model. |
| FR-7 | `limit` 1–10, default 3. Results ordered by score, highest first. |
| FR-8 | `POST /knowledge/reindex` (agents only) rebuilds the index from the database and removes entries that are no longer resolved/closed. |
| FR-9 | UI: ticket detail page shows "Similar resolved tickets" (title link, status, score as a percentage and a bar, resolution); a Knowledge page offers the free-text search. Loading, empty and error states. |

## Access and errors
- All three endpoints need a signed-in user (401). `/tickets/{id}/similar` uses the normal ticket check
  (`AsyncAccessibleTicket`: 404 unknown, 403 not yours). Reindex: 403 for employees.
- Employees are filtered **twice**: in the vector search (`requester_id`) and again in the database with
  `visible_to`. Every result is re-read from the database, so a stale index entry (deleted, reopened, not visible)
  is never shown.
- Index or model unavailable → 503 Problem `knowledge-unavailable` with `Retry-After: 30`; the rest of the app keeps
  working. An index update failure never undoes the status change (background task, logged).
- Invalid `q` / `limit` → 422 Problem Details.

## Non-functional
- Local p95 latency of the similarity endpoints < 1.5 s (curriculum target), measured with `hey`.
- No paid API, no key, no ticket text sent to a third party: the embedding model runs locally.
- Tests never load the real model and never use the network (deterministic fake embedder).

## Embedding model – choice and curriculum deviation
The curriculum lists an "Embedding API". I use a **local** model instead: `all-MiniLM-L6-v2` (sentence-transformers,
384 dimensions) as ONNX, run with onnxruntime through ChromaDB's bundled embedding function.
Reasons: no paid subscription; Groq (our LLM provider) offers no embeddings endpoint, so it cannot be used for this;
ticket text (which can contain personal data) stays on the machine; ~20 ms per query on a laptop CPU.
Cost: ~80 MB model download on first use; quality below large hosted embedding models (measured below).
The `Embedder` protocol keeps the model replaceable by a hosted embedding API with one new class.

## Evaluation (defined before running it)
- Corpus: 40 synthetic resolved tickets in 13 problem areas (`backend/eval/knowledge/resolved_tickets.json`).
- 10 test queries written in different words from the tickets (paraphrases, symptoms), each with the problem area
  it belongs to (`queries.json`), fixed before the first run.
- A query is **relevant** when the **top-1** suggestion is a ticket that solves the same problem (same problem
  area and a fix that would help the person). The top-3 lists are recorded as well.
- Pass: ≥ 7/10 relevant. Judgement sheet: `03-Evidence/60-knowledge-base/evaluation-sheet.md`.

## Out of scope
Re-ranking with an LLM, hybrid keyword search, multilingual tickets, embedding comments.

## Acceptance
All FRs covered by tests (backend unit + API, frontend component, Playwright end-to-end); ≥ 7/10 relevant queries;
p95 < 1.5 s; existing tests unchanged in intent and passing.
