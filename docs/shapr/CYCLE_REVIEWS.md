# Cycle Reviews

## Cycle 0 — Environment & Initial Schema Baseline (Completed 2026-11-24)
- **Objective:** Set up Ubuntu 24.04 VM, Python 3.12 `.venv`, PostgreSQL (`esign_db`, `esign_test_db`), FastAPI `/health`, and initial `workflows`/`approvers` tables.
- **Work Completed:** Repo initialised, `alembic` configured with migration `13dea98c5bb5`, `tests/conftest.py`, `test_health.py`, and `test_models.py` created.
- **Test Evidence:** `pytest -v` (7 tests covering `/health` and `Workflow`/`Approver` constraints).
- **Lessons Learned / Handoff:** SHAPR docs and `.env.example` were left empty during initial setup; populated at start of Cycle 1 before starting `auth_tokens` and API routes.

## Cycle 1 — Foundation, Contracts & AuthToken Schema (In Progress)
- **Objective:** Populate all SHAPR records, add `AuthToken` model + Alembic migration, add `client` test fixture, and verify Mailpit.
- **Work Completed:** *(Fill in at cycle close)*
- **Test Evidence:** *(Paste exact `pytest -v` output at cycle close)*
- **Lessons Learned / Handoff:** *(Fill in before tagging `v0.1-baseline`)*