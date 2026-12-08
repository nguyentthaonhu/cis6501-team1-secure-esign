# CURRENT_STATE.md — Secure Sequential E-Approval Demonstrator

## Active Cycle
- **Cycle:** Cycle 4 in progress — Work Package 6 (Jinja2 browser UI) ready for review on `nhu/cycle-4-ui`; Work Package 5 (PDF Approval Certificate) on `natalie/cycle-4-pdf`
- **Date:** 2026-12-08

## Working Features
- `GET /health` endpoint returning `{"status": "ok"}`.
- Database models for `workflows`, `approvers`, and `auth_tokens` migrated to PostgreSQL via Alembic (`13dea98c5bb5` -> `0c562b1cc666`).
- Environment template `.env.example` and local `.env` synced with DB URLs, Mailpit SMTP, `BASE_URL`, `APP_SECRET`, expiry/attempt limits, and `UPLOAD_DIR=storage/uploads`.
- Local Mailpit (`v1.31.6`) verified for SMTP delivery (`localhost:1025`) and Web UI/API capture (`localhost:8025`).
- Cryptographic service `app/services/auth_service.py` implementing `hash_magic_token`, `generate_magic_token`, `generate_verification_code`, and constant-time `verify_code` (zero secret logging/persistence).
- Local SMTP email service `app/services/email_service.py` implementing `send_email` configured via `SMTP_HOST`, `SMTP_PORT`, and `MAIL_FROM`.
- Coordinator Workflow API (`app/routes/workflows.py`, `app/services/workflow_service.py`) implementing `POST /api/workflows`, `GET /api/workflows`, `GET /api/workflows/{workflow_id}`, `POST /api/workflows/{workflow_id}/activate`, plus reusable `prepare_stage_magic_links` and `issue_magic_link` (with prior-token `revoked_at` revocation) with local PDF storage under gitignored `storage/uploads/` (`UPLOAD_DIR` override).
- Multi-order sequential and parallel approval confirmation (`app/routes/approvals.py`, `app/services/approval_service.py`) implementing `GET /approve?token=...`, `POST /api/approve/request-code`, and `POST /api/approve/confirm` with parallel stage wait, atomic next-stage Magic Link dispatch, workflow completion, persistent 5-attempt permanent lockout (`ApprovalLockedError` -> HTTP `429`), UTC expiry, single-use/revocation/sequence enforcement, and zero raw secret logging/storage.
- Uvicorn access-log query-string redaction (`app/logging_config.py`, wired in `app/main.py`) masking `?token=` and `?code=` values as `[REDACTED]`.
- Repeatable local helper scripts (`scripts/start.sh`, `scripts/test.sh`, `scripts/reset.sh`) for one-command migrations + Mailpit + Uvicorn startup, `pytest -v` execution, and clean local `esign_db` + `storage/` reset.
- Isolated test database harness and FastAPI `client` fixture in `tests/conftest.py` running against `TEST_DATABASE_URL` (44/44 tests passing, including the full 5-order / 6-persona demo scenario in `tests/test_approvals.py` and dedicated security suite in `tests/test_security.py`).
- **Browser UI (Work Package 6, `nhu/cycle-4-ui`):** Jinja2 pages + vanilla JS calling the existing JSON API — Coordinator Dashboard `GET /` (list, create draft with PDF upload and dynamic approver rows incl. parallel orders, "Load demo approvers", activate), Coordinator Status Page `GET /workflows/{workflow_id}` (stage-by-stage progress incl. parallel approvers, typed names, UTC timestamps, 5 s live refresh, PDF preview, certified PDF download), and Approver Confirmation Page `GET /approve?token=...` (served as HTML when `Accept: text/html`; JSON contract unchanged for API clients/tests) with Step 1 "Email me a code", Step 2 code + typed name, "Confirm approval", and friendly expired/used/replaced/not-your-turn/locked states. Raw tokens are never rendered into HTML (`Referrer-Policy: no-referrer`, `Cache-Control: no-store`). Shared code: `app/templating.py`, `app/routes/pages.py`, `app/templates/`, `app/static/`. Tests: `tests/test_pages.py` (51/51 suite passing on the branch).

## Known Defects / Blockers
- PDF preview and certified-download buttons call the Work Package 5 endpoints (`/api/workflows/{id}/pdf`, `/api/workflows/{id}/pdf/certified`, `/api/approve/pdf`). Until `natalie/cycle-4-pdf` is merged they show a "Preview not available yet" fallback. Verified working together on a local test merge (58/58 tests).
- Expected merge conflict when both Cycle 4 branches reach `main`: the import block at the top of `app/routes/approvals.py` (keep both sides: `os`, `Path`, `Request`, `FileResponse`).

## Next Bounded Task
- **Cycle 4 close-out:** Review and merge `natalie/cycle-4-pdf` (WP5) and `nhu/cycle-4-ui` (WP6), then run the full 6-persona demo in the browser (dashboard → Mailpit → approver pages → certified PDF download) and record UAT evidence for Work Package 7.
