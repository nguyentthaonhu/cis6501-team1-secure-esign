# CURRENT_STATE.md — Secure Sequential E-Approval Demonstrator

## Active Cycle
- **Cycle:** Cycle 1 Complete (ready for `v0.1-baseline` tag) → Next: Cycle 2 — Coordinator Workflow API
- **Date:** 2026-11-24

## Working Features
- `GET /health` endpoint returning `{"status": "ok"}`.
- Database models for `workflows`, `approvers`, and `auth_tokens` migrated to PostgreSQL via Alembic (`13dea98c5bb5` -> `0c562b1cc666`).
- Environment template `.env.example` configured with DB URLs, Mailpit SMTP, `BASE_URL`, app secret, and expiry/attempt limits.
- Local Mailpit (`v1.31.6`) verified for SMTP delivery (`localhost:1025`) and Web UI/API capture (`localhost:8025`).
- All SHAPR baseline records populated and Cycle 1 closed in `docs/shapr/`.
- Isolated test database harness and FastAPI `client` fixture (overriding `get_db`) in `tests/conftest.py` running against `TEST_DATABASE_URL` (12/12 tests passing).

## Known Defects / Blockers
- None currently identified.

## Next Bounded Task
- **Cycle 2 / Task 2.1:** Implement Coordinator Workflow API (`POST /api/workflows`, `GET /api/workflows`, `GET /api/workflows/{workflow_id}`) with local PDF upload storage, dynamic ordered approvers, and API tests in `tests/test_workflows.py` (after merging Cycle 1 to `main` and tagging `v0.1-baseline`).
