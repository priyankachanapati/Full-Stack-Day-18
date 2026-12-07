---
paths:
  - "backend/**/*.py"
---
- Routes live in `routers/` and stay thin: dependencies from `dependencies.py` (`AsyncDb`, `AsyncCurrentUser`, `AsyncAccessibleTicket`, `Now`; sync `Db`/`CurrentUser`/`AccessibleTicket` for AI and agent routes).
- Get one ticket only through `AccessibleTicket`; limit ticket queries with `visible_to`.
- Input models forbid extra fields; responses are Pydantic models; errors come from `errors.py`.
- Schema change: Alembic migration. API change: update `docs/openapi-spec.json` and export `docs/openapi.json`.
- Tests: fixed times through `get_now`; add every new route to the matrix in `tests/test_authorization.py`.
- ORM with bound parameters only. Type hints on every function. Line length 100.
