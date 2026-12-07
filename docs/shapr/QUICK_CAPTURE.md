# Quick Capture

> **Rule (`AGENTS.md`):** Append whenever a bug, edge case, or AI mistake is caught during coding. Keep entries brief (1–2 lines).

| Date | Category | Issue / Catch | Resolution / Guardrail |
| :--- | :--- | :--- | :--- |
| 2026-11-24 | Environment / Deprecation | Running PyMuPDF with `import fitz` in `.venv` emits a deprecation warning (`The fitz API is deprecated... Use import pymupdf instead.`), and system `python3` lacks project packages. | Use `import pymupdf` in `app/services/pdf_service.py` and always run commands inside the activated `.venv`. |
| 2026-11-24 | AI Mistake | Initial `FUNCTION_CONTRACTS.md` draft documented `get_db()` with a return type annotation (`-> Generator[Session, None, None]`) not present in `app/db/database.py`. | Audited live DB, Alembic state, and source files directly; updated contract to match actual code (`get_db()`). |
| 2026-11-24 | AI Mistake | An AI-drafted `DECISION_LOG.md` included unverified dates/A1 claims and ambiguously listed dropping "resend/revocation UI" despite replacement-token revocation (`revoked_at`) being mandatory. | Cross-checked against git history and `docs/specs/`; kept only repo-verified decisions in `DECISION_LOG.md`. |
| 2026-11-24 | Testing Gap | `tests/test_health.py` creates a raw `TestClient(app)` directly, which would hit `esign_db` instead of `esign_test_db` once routes depend on `get_db()`. | Add a `client` fixture in `tests/conftest.py` overriding `get_db` with `db_session` before writing DB-backed API tests. |
| 2026-11-24 | Security / Logging | `httpx2` (TestClient) and Uvicorn's default access log echo full request URLs including `?token=...` on `GET /approve`. | Filtered `httpx`/`httpcore` client logs in `tests/test_approvals.py` and installed `SensitiveQueryParamFilter` (`app/logging_config.py`) on `uvicorn.access` via `app/main.py` so `?token=`/`?code=` values log as `[REDACTED]`. |
| 2026-11-25 | Bug / Scripting | `python-dotenv`'s `load_dotenv()` (without an explicit path) raises `AssertionError` in `find_dotenv()` when executed via `python3 - <<'PY'` stdin heredoc in `scripts/reset.sh`. | Pass `load_dotenv(".env")` explicitly whenever invoking `python-dotenv` from inline shell heredocs. |
