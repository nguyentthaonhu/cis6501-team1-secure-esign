# CURRENT_STATE.md — Secure Sequential E-Approval Demonstrator

## Active Cycle
- **Cycle:** Cycle 1 — Foundation, Contracts & AuthToken Schema
- **Date:** 2026-11-24

## Working Features
- `GET /health` endpoint returning `{"status": "ok"}`.
- Database models for `workflows` and `approvers` migrated to PostgreSQL via Alembic (`13dea98c5bb5`).
- Environment template `.env.example` configured with DB URLs, Mailpit SMTP, `BASE_URL`, app secret, and expiry/attempt limits.
- All SHAPR baseline records populated in `docs/shapr/` (`CURRENT_STATE.md`, `FUNCTION_CONTRACTS.md`, `DECISION_LOG.md`, `QUICK_CAPTURE.md`, `TEAM_ALLOCATION.md`, `CYCLE_REVIEWS.md`).
- Isolated test database harness in `tests/conftest.py` running against `TEST_DATABASE_URL` (7/7 tests passing).

## Known Defects / Blockers
- `tests/test_health.py` uses a raw `TestClient(app)` directly; a `client` fixture overriding `get_db` is required before writing DB-backed API tests.

## Next Bounded Task
- **Task 1.1:** Add `AuthToken` model to `app/db/models.py`, generate and apply Alembic migration, add `client` test fixture in `tests/conftest.py`, add unit tests in `tests/test_models.py`, and verify local Mailpit before closing Cycle 1 (`v0.1-baseline`).
