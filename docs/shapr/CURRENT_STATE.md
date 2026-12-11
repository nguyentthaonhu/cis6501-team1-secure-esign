# CURRENT_STATE.md — Secure Sequential E-Approval Demonstrator

## Active Cycle
- **Cycle:** Cycle 4 complete — WP5 (PR #4, `31b0705`) and WP6 (PR #5, `62cd026`) both merged into `main` (58/58 tests passing); documentation updates in progress on `sarik/documentation` (`README.md` Current status table and `Project structure` `docs/` file index updated).
- **Date:** 2026-12-11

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
- Repeatable local helper scripts (`scripts/start.sh`, `scripts/test.sh`, `scripts/reset.sh`) for one-command migrations + Mailpit + Uvicorn startup, `pytest -v` execution, and clean local `esign_db` + `storage/` reset — documented with manual alternatives and CLI flags in `README.md`.
- **PDF & Approval Certificate (Work Package 5, PR #4):** `app/services/pdf_service.py` (ReportLab + PyMuPDF) appending a 1-page Approval Certificate to untouched original pages on workflow completion (`FINALIZED_DIR`, default `storage/finalized/`), PDF preview/download routes (`GET /api/workflows/{workflow_id}/pdf`, `GET /api/workflows/{workflow_id}/pdf/certified` with `409` until completed, `GET /api/approve/pdf?token=...`), 7 tests in `tests/test_pdf.py`, and GitHub Actions CI (`.github/workflows/tests.yml`).
- **Browser UI (Work Package 6, PR #5):** Jinja2 pages + vanilla JS calling the existing JSON API — Coordinator Dashboard `GET /` (list, create draft with PDF upload and dynamic approver rows incl. parallel orders, "Load demo approvers", activate), Coordinator Status Page `GET /workflows/{workflow_id}` (stage-by-stage progress incl. parallel approvers, typed names, UTC timestamps, 5 s live refresh, PDF preview, certified PDF download), and Approver Confirmation Page `GET /approve?token=...` (served as HTML when `Accept: text/html`; JSON contract unchanged for API clients/tests) with Step 1 "Email me a code", Step 2 code + typed name, "Confirm approval", and friendly expired/used/replaced/not-your-turn/locked states. Raw tokens are never rendered into HTML (`Referrer-Policy: no-referrer`, `Cache-Control: no-store`). Shared code: `app/templating.py`, `app/routes/pages.py`, `app/templates/`, `app/static/`. Tests: `tests/test_pages.py`.
- Isolated test database harness and FastAPI `client` fixture in `tests/conftest.py` running against `TEST_DATABASE_URL` (**58/58 tests passing**, including the full 5-order / 6-persona demo scenario in `tests/test_approvals.py`, security suite in `tests/test_security.py`, PDF certificate tests in `tests/test_pdf.py`, and browser UI tests in `tests/test_pages.py`).

## Known Defects / Blockers
- None currently identified.

## Next Bounded Task
- **Cycle 5 / Work Package 7:** Record UAT evidence from the full 6-persona browser demo, finish updating `README.md` for the browser UI, and build the release OVA.
