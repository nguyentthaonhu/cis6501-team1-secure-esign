# CURRENT_STATE.md — Secure Sequential E-Approval Demonstrator

## Active Cycle
- **Cycle:** Cycle 3 In Progress (`sarik/cycle-3`) — Sequential/Parallel Progression & Security Edge Cases (Task 3.1 Complete)
- **Date:** 2026-11-25

## Working Features
- `GET /health` endpoint returning `{"status": "ok"}`.
- Database models for `workflows`, `approvers`, and `auth_tokens` migrated to PostgreSQL via Alembic (`13dea98c5bb5` -> `0c562b1cc666`).
- Environment template `.env.example` and local `.env` synced with DB URLs, Mailpit SMTP, `BASE_URL`, `APP_SECRET`, expiry/attempt limits, and `UPLOAD_DIR=storage/uploads`.
- Local Mailpit (`v1.31.6`) verified for SMTP delivery (`localhost:1025`) and Web UI/API capture (`localhost:8025`).
- Cryptographic service `app/services/auth_service.py` implementing `hash_magic_token`, `generate_magic_token`, `generate_verification_code`, and constant-time `verify_code` (zero secret logging/persistence).
- Local SMTP email service `app/services/email_service.py` implementing `send_email` configured via `SMTP_HOST`, `SMTP_PORT`, and `MAIL_FROM`.
- Coordinator Workflow API (`app/routes/workflows.py`, `app/services/workflow_service.py`) implementing `POST /api/workflows`, `GET /api/workflows`, `GET /api/workflows/{workflow_id}`, `POST /api/workflows/{workflow_id}/activate`, plus reusable `prepare_stage_magic_links` and `issue_magic_link` (with prior-token revocation) with local PDF storage under gitignored `storage/uploads/` (`UPLOAD_DIR` override).
- Multi-order sequential and parallel approval confirmation (`app/routes/approvals.py`, `app/services/approval_service.py`) implementing `GET /approve?token=...`, `POST /api/approve/request-code`, and `POST /api/approve/confirm` with parallel stage wait, atomic next-stage Magic Link dispatch, workflow completion, and full 5-order / 6-persona demo scenario coverage.
- Uvicorn access-log query-string redaction (`app/logging_config.py`, wired in `app/main.py`) masking `?token=` and `?code=` values as `[REDACTED]`.
- Isolated test database harness and FastAPI `client` fixture in `tests/conftest.py` running against `TEST_DATABASE_URL` (35/35 tests passing).

## Known Defects / Blockers
- None currently identified.

## Next Bounded Task
- **Cycle 3 / Task 3.2:** Harden security controls in `app/services/approval_service.py` and `app/routes/approvals.py` (`ApprovalLockedError` -> HTTP `429` across all three approval endpoints, persistent 5-attempt lockout, replacement link/code revocation) and create the comprehensive security test suite in `tests/test_security.py`.
