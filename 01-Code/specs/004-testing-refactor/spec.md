# Spec 004 – Test pyramid, edit ticket and safe triage refactor (Day 16, FS08)

Status: implemented on branch `001-automated-testing-refactoring`; learner review pending.

## Requirements
- R1 Backend coverage >= 80% with meaningful assertions (checked state, messages, permissions).
- R2 Isolated test databases (file from migrations, or in-memory); no test touches the development database.
- R3 No automated test reaches a model provider; LLM answers, errors, waits and clocks are scripted.
- R4 Three Playwright flows (create, update, close) stable across three consecutive runs, no retries.
- R5 AI triage module refactored with an AI assistant, one accepted proposal per commit; public behaviour identical
  (golden characterization tests recorded before the change).
- R6 Edit ticket: an employee or support agent who may access a ticket can change its title, description and priority
  in the UI (existing `PATCH /tickets/{id}`, same permissions). Only changed fields are sent. The form starts closed.

## Out of scope
New API endpoints; changes to prompts, schemas, permissions or the approval flow.
