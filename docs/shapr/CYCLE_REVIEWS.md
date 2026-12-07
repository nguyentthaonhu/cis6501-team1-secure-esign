# Cycle Reviews

## Cycle 0 — Environment & Initial Schema Baseline (Completed 2026-09-29)
- **Objective:** Set up Ubuntu 24.04 VM, Python 3.12 `.venv`, PostgreSQL (`esign_db`, `esign_test_db`), FastAPI `/health`, and initial `workflows`/`approvers` tables.
- **Work Completed:** Repo initialised (`08ab461`, `6328b89`), `alembic` configured with migration `13dea98c5bb5` (`2f9ff84`), `tests/conftest.py`, `tests/test_health.py`, `tests/test_models.py`, and `README.md` (`cba5079`) created.
- **Test Evidence:** Verified baseline via `source .venv/bin/activate && pytest -v`:
  ```text
  tests/test_health.py::test_health_returns_ok PASSED                      [ 14%]
  tests/test_models.py::test_new_workflow_starts_as_draft PASSED           [ 28%]
  tests/test_models.py::test_approvers_are_returned_in_order_including_parallel PASSED [ 42%]
  tests/test_models.py::test_same_email_cannot_be_added_twice_to_one_workflow PASSED [ 57%]
  tests/test_models.py::test_order_number_must_be_at_least_one PASSED      [ 71%]
  tests/test_models.py::test_unknown_status_is_rejected PASSED             [ 85%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_approvers PASSED [100%]

  ============================== 7 passed in 0.55s ===============================
  ```
- **Lessons Learned / Handoff:** SHAPR docs and `.env.example` were left empty during initial setup; populated at start of Cycle 1 (`2026-11-24`) before starting `auth_tokens` and API routes.

## Cycle 1 — Foundation, Contracts & AuthToken Schema (Completed 2026-11-24)
- **Objective:** Populate all SHAPR records, add `AuthToken` model + Alembic migration, add `client` test fixture, and verify Mailpit.
- **Work Completed:**
  - Populated `.env.example` and all SHAPR documentation (`CURRENT_STATE.md`, `FUNCTION_CONTRACTS.md`, `DECISION_LOG.md`, `QUICK_CAPTURE.md`, `TEAM_ALLOCATION.md`, `CYCLE_REVIEWS.md`).
  - Added `AuthToken` ORM model and bidirectional `Approver.auth_tokens` relationship in `app/db/models.py` matching `FUNCTION_CONTRACTS.md`.
  - Generated, inspected, and applied Alembic migration `0c562b1cc666_create_auth_tokens_table.py` (`alembic upgrade head` -> `0c562b1cc666 (head)`).
  - Added `client` test fixture overriding `get_db` with `db_session` in `tests/conftest.py`, updated `tests/test_health.py` to use it, and added 5 `AuthToken` unit tests in `tests/test_models.py`.
  - Verified local Mailpit (`v1.31.6` at `/usr/local/bin/mailpit`) via SMTP (`localhost:1025`) and Web API (`http://localhost:8025/api/v1/messages`, 1 fictional smoke-test message captured).
- **Test Evidence:** Verified via `source .venv/bin/activate && pytest -v`:
  ```text
  tests/test_health.py::test_health_returns_ok PASSED                      [  8%]
  tests/test_models.py::test_new_workflow_starts_as_draft PASSED           [ 16%]
  tests/test_models.py::test_approvers_are_returned_in_order_including_parallel PASSED [ 25%]
  tests/test_models.py::test_same_email_cannot_be_added_twice_to_one_workflow PASSED [ 33%]
  tests/test_models.py::test_order_number_must_be_at_least_one PASSED      [ 41%]
  tests/test_models.py::test_unknown_status_is_rejected PASSED             [ 50%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_approvers PASSED [ 58%]
  tests/test_models.py::test_auth_token_creation_defaults_and_nullable_fields PASSED [ 66%]
  tests/test_models.py::test_auth_token_bidirectional_relationship_with_approver PASSED [ 75%]
  tests/test_models.py::test_deleting_an_approver_deletes_its_auth_tokens PASSED [ 83%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_auth_tokens PASSED [ 91%]
  tests/test_models.py::test_auth_tokens_link_token_hash_is_indexed PASSED [100%]

  ============================== 12 passed in 0.41s ==============================
  ```
- **Lessons Learned / Handoff:**
  - Always cross-check AI-drafted contracts/logs directly against live PostgreSQL, Alembic state, and `git log` (two documentation inaccuracies caught and recorded in `QUICK_CAPTURE.md`).
  - Use `import pymupdf` instead of deprecated `import fitz` in Cycle 4 (`pdf_service.py`), and note Mailpit is not a background daemon by default (must be started via `scripts/start.sh`).
  - Ready to commit, merge `sarik` -> `main`, tag `v0.1-baseline`, and begin Cycle 2 (Coordinator Workflow API endpoints in `app/routes/workflows.py` and `app/services/workflow_service.py`).