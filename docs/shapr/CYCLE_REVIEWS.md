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

## Cycle 1 — Foundation, Contracts & AuthToken Schema (In Progress)
- **Objective:** Populate all SHAPR records, add `AuthToken` model + Alembic migration, add `client` test fixture, and verify Mailpit.
- **Work Completed:** *(Fill in at cycle close)*
- **Test Evidence:** *(Paste exact `pytest -v` output at cycle close)*
- **Lessons Learned / Handoff:** *(Fill in before tagging `v0.1-baseline`)*