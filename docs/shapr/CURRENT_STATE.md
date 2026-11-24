# CURRENT_STATE.md — Secure Sequential E-Approval Demonstrator

## Active Cycle
- **Cycle:** Cycle 2 Complete (ready for Cycle 2 review/tag) → Next: Cycle 3 — Approver Authentication & Confirmation Flow
- **Date:** 2026-11-24

## Working Features
- `GET /health` endpoint returning `{"status": "ok"}`.
- Database models for `workflows`, `approvers`, and `auth_tokens` migrated to PostgreSQL via Alembic (`13dea98c5bb5` -> `0c562b1cc666`).
- Environment template `.env.example` configured with DB URLs, Mailpit SMTP, `BASE_URL`, app secret, and expiry/attempt limits.
- Local Mailpit (`v1.31.6`) verified for SMTP delivery (`localhost:1025`) and Web UI/API capture (`localhost:8025`).
- Cryptographic service `app/services/auth_service.py` implementing `hash_magic_token`, `generate_magic_token`, `generate_verification_code`, and constant-time `verify_code` (zero secret logging/persistence).
- Local SMTP email service `app/services/email_service.py` implementing `send_email` configured via `SMTP_HOST`, `SMTP_PORT`, and `MAIL_FROM`.
- Coordinator Workflow API (`app/routes/workflows.py`, `app/services/workflow_service.py`) implementing `POST /api/workflows`, `GET /api/workflows`, `GET /api/workflows/{workflow_id}`, and `POST /api/workflows/{workflow_id}/activate` with local PDF storage under gitignored `storage/uploads/` (`UPLOAD_DIR` override), sequential `WF-XXXX` references, dynamic/parallel approvers, and hashed Magic Link dispatch.
- Single-approver confirmation vertical slice (`app/routes/approvals.py`, `app/services/approval_service.py`) implementing `GET /approve?token=...` (read-only context), `POST /api/approve/request-code`, and `POST /api/approve/confirm` (explicit confirmation, token consumption, single-approver completion; zero raw secret logging/storage).
- Uvicorn access-log query-string redaction (`app/logging_config.py`, wired in `app/main.py`) masking `?token=` and `?code=` values as `[REDACTED]`.
- Isolated test database harness and FastAPI `client` fixture in `tests/conftest.py` running against `TEST_DATABASE_URL` (32/32 tests passing).

## Known Defects / Blockers
- None currently identified.

## Next Bounded Task
- **Cycle 2 Closeout / Cycle 3 Task 3.1:** Append Cycle 2 review to `docs/shapr/CYCLE_REVIEWS.md` and tag Cycle 2 baseline; then expand `app/services/approval_service.py` + `app/services/workflow_service.py` for multi-order sequential/parallel progression, replacement token/code revocation (`revoked_at`), 5-attempt lockout enforcement, and full security edge-case tests in `tests/test_approvals.py`.
