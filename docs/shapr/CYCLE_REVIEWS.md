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

## Cycle 2 — Core Auth/Email Services, Coordinator API & Single-Approver Vertical Slice (Completed 2026-11-24)
- **Objective:** Build cryptographic Magic Link/6-digit code and Mailpit SMTP services, implement the Coordinator Workflow API + activation, deliver the single-approver explicit confirmation vertical slice, and harden access logging against raw token leakage.
- **Work Completed:**
  - Implemented `app/services/auth_service.py` (`hash_magic_token`, `generate_magic_token`, `generate_verification_code`, constant-time `verify_code` preserving `submitted_code` contract) and `app/services/email_service.py` (`send_email` via `smtplib` targeting Mailpit).
  - Implemented `app/services/workflow_service.py` and `app/routes/workflows.py` (`POST /api/workflows`, `GET /api/workflows`, `GET /api/workflows/{workflow_id}`, `POST /api/workflows/{workflow_id}/activate`) with local PDF validation & storage under gitignored `storage/uploads/` (`UPLOAD_DIR`), atomic sequential `WF-XXXX` references, dynamic/parallel approvers, and hashed Magic Link dispatch.
  - Implemented single-approver confirmation vertical slice in `app/services/approval_service.py` and thin controller `app/routes/approvals.py` (`GET /approve?token=...`, `POST /api/approve/request-code`, `POST /api/approve/confirm`) ensuring explicit confirmation only and zero raw secret storage/logging.
  - Added `app/logging_config.py` (`SensitiveQueryParamFilter`) wired in `app/main.py` to redact `?token=` and `?code=` query values in `uvicorn.access` logs.
  - Synced `.env.example` and local `.env` (including `UPLOAD_DIR=storage/uploads`), gitignored `storage/`, and updated SHAPR records (`CURRENT_STATE.md`, `FUNCTION_CONTRACTS.md`, `DECISION_LOG.md`, `QUICK_CAPTURE.md`, `TEAM_ALLOCATION.md`).
  - Added 20 new unit/API tests across `tests/test_services.py`, `tests/test_workflows.py`, `tests/test_approvals.py`, and `tests/test_logging.py`.
- **Test Evidence:** Verified via `source .venv/bin/activate && pytest -v`:
  ```text
  tests/test_approvals.py::test_single_approver_vertical_slice_end_to_end PASSED [  3%]
  tests/test_approvals.py::test_get_approve_rejects_invalid_revoked_and_expired_tokens PASSED [  6%]
  tests/test_approvals.py::test_confirm_rejects_wrong_code_expired_code_and_blank_typed_name PASSED [  9%]
  tests/test_health.py::test_health_returns_ok PASSED                      [ 12%]
  tests/test_logging.py::test_redact_sensitive_query_params_masks_token_and_code PASSED [ 15%]
  tests/test_logging.py::test_uvicorn_access_logger_redacts_magic_link_token_with_access_formatter PASSED [ 18%]
  tests/test_models.py::test_new_workflow_starts_as_draft PASSED           [ 21%]
  tests/test_models.py::test_approvers_are_returned_in_order_including_parallel PASSED [ 25%]
  tests/test_models.py::test_same_email_cannot_be_added_twice_to_one_workflow PASSED [ 28%]
  tests/test_models.py::test_order_number_must_be_at_least_one PASSED      [ 31%]
  tests/test_models.py::test_unknown_status_is_rejected PASSED             [ 34%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_approvers PASSED [ 37%]
  tests/test_models.py::test_auth_token_creation_defaults_and_nullable_fields PASSED [ 40%]
  tests/test_models.py::test_auth_token_bidirectional_relationship_with_approver PASSED [ 43%]
  tests/test_models.py::test_deleting_an_approver_deletes_its_auth_tokens PASSED [ 46%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_auth_tokens PASSED [ 50%]
  tests/test_models.py::test_auth_tokens_link_token_hash_is_indexed PASSED [ 53%]
  tests/test_services.py::test_generate_magic_token_format_hash_and_randomness PASSED [ 56%]
  tests/test_services.py::test_hash_magic_token_is_deterministic_sha256_hex PASSED [ 59%]
  tests/test_services.py::test_generate_verification_code_format_hmac_and_randomness PASSED [ 62%]
  tests/test_services.py::test_generate_verification_code_preserves_leading_zeros PASSED [ 65%]
  tests/test_services.py::test_verify_code_valid_and_invalid_cases PASSED  [ 68%]
  tests/test_services.py::test_verify_code_uses_constant_time_compare_digest PASSED [ 71%]
  tests/test_services.py::test_verification_code_helpers_require_app_secret PASSED [ 75%]
  tests/test_services.py::test_send_email_dispatches_via_configured_smtp PASSED [ 78%]
  tests/test_services.py::test_send_email_uses_default_mailpit_settings PASSED [ 81%]
  tests/test_workflows.py::test_create_draft_workflow_with_dynamic_ordered_approvers PASSED [ 84%]
  tests/test_workflows.py::test_create_workflow_rejects_non_pdf_files PASSED [ 87%]
  tests/test_workflows.py::test_create_workflow_rejects_zero_or_invalid_approvers PASSED [ 90%]
  tests/test_workflows.py::test_list_and_get_workflows PASSED              [ 93%]
  tests/test_workflows.py::test_activate_workflow_creates_hashed_tokens_and_emails_stage_one PASSED [ 96%]
  tests/test_workflows.py::test_activate_workflow_rejects_missing_or_already_active PASSED [100%]

  ============================== 32 passed in 0.78s ==============================
  ```
- **Lessons Learned / Handoff:**
  - Always cross-check external prompts against `FUNCTION_CONTRACTS.md` and prior agreed design decisions (caught `verify_code` parameter name `submitted_code` vs `raw_code`, upload path `storage/uploads/` vs `uploads/`, and extracted `approval_service.py` + `hash_magic_token` before closeout).
  - Test-client log assertions caught that Uvicorn/HTTP access logs echo `?token=...` query strings by default; resolved cleanly in `app/logging_config.py`.
  - Ready to commit closeout, merge `sarik/cycle-2` -> `main`, tag `v0.2-vertical-slice`, and begin Cycle 3 (multi-order sequential/parallel progression, replacement token/code revocation, and 5-attempt lockout enforcement).

## Cycle 3 — Sequential/Parallel Progression & Security Controls (Completed 2026-11-25)
- **Objective:** Expand single-approver confirmation into full multi-order sequential and parallel progression (verified with the 5-order, 6-persona demo scenario), implement replacement link/code revocation and persistent 5-attempt permanent lockout, and add a dedicated security test suite.
- **Work Completed:**
  - Extracted reusable Magic Link issuance helpers (`prepare_stage_magic_links`, `issue_magic_link`) with prior active token revocation (`revoked_at = utc_now()`) in `app/services/workflow_service.py`, and refactored `activate_workflow` to reuse them.
  - Updated `app/services/approval_service.py` (`confirm_approval`) to wait while parallel peers at the same `order_number` remain `pending`, unlock and email all approvers at the next lowest `order_number` once a stage finishes (including non-contiguous order gaps), complete the workflow after the final stage, and roll back atomically if next-stage email dispatch fails.
  - Hardened security controls in `app/services/approval_service.py` and `app/routes/approvals.py`: added `ApprovalLockedError` mapped to HTTP `429 Too Many Requests` inside `_get_valid_auth_token` so `GET /approve`, `POST /api/approve/request-code`, and `POST /api/approve/confirm` uniformly enforce permanent 5-attempt lockout while preserving HTTP `400` for expiry/revoked/consumed/wrong-code/wrong-sequence.
  - Added 3 progression tests in `tests/test_approvals.py` (including the full 5-order, 6-persona demo scenario from `docs/specs/04_ui_and_testing.md`) and 9 security edge-case tests in `tests/test_security.py`.
  - Updated SHAPR records (`CURRENT_STATE.md`, `FUNCTION_CONTRACTS.md`, `DECISION_LOG.md`, `TEAM_ALLOCATION.md`, `CYCLE_REVIEWS.md`).
- **Test Evidence:** Verified via `source .venv/bin/activate && pytest -v`:
  ```text
  tests/test_approvals.py::test_single_approver_vertical_slice_end_to_end PASSED [  2%]
  tests/test_approvals.py::test_get_approve_rejects_invalid_revoked_and_expired_tokens PASSED [  4%]
  tests/test_approvals.py::test_confirm_rejects_wrong_code_expired_code_and_blank_typed_name PASSED [  6%]
  tests/test_approvals.py::test_six_persona_sequential_and_parallel_demo_end_to_end PASSED [  9%]
  tests/test_approvals.py::test_non_contiguous_order_numbers_progress_sequentially PASSED [ 11%]
  tests/test_approvals.py::test_stage_advancement_rolls_back_if_next_stage_email_fails PASSED [ 13%]
  tests/test_health.py::test_health_returns_ok PASSED                      [ 15%]
  tests/test_logging.py::test_redact_sensitive_query_params_masks_token_and_code PASSED [ 18%]
  tests/test_logging.py::test_uvicorn_access_logger_redacts_magic_link_token_with_access_formatter PASSED [ 20%]
  tests/test_models.py::test_new_workflow_starts_as_draft PASSED           [ 22%]
  tests/test_models.py::test_approvers_are_returned_in_order_including_parallel PASSED [ 25%]
  tests/test_models.py::test_same_email_cannot_be_added_twice_to_one_workflow PASSED [ 27%]
  tests/test_models.py::test_order_number_must_be_at_least_one PASSED      [ 29%]
  tests/test_models.py::test_unknown_status_is_rejected PASSED             [ 31%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_approvers PASSED [ 34%]
  tests/test_models.py::test_auth_token_creation_defaults_and_nullable_fields PASSED [ 36%]
  tests/test_models.py::test_auth_token_bidirectional_relationship_with_approver PASSED [ 38%]
  tests/test_models.py::test_deleting_an_approver_deletes_its_auth_tokens PASSED [ 40%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_auth_tokens PASSED [ 43%]
  tests/test_models.py::test_auth_tokens_link_token_hash_is_indexed PASSED [ 45%]
  tests/test_security.py::test_expired_magic_link_rejected_across_all_endpoints PASSED [ 47%]
  tests/test_security.py::test_expired_verification_code_and_missing_code_rejected PASSED [ 50%]
  tests/test_security.py::test_consumed_magic_link_and_code_cannot_be_reused PASSED [ 52%]
  tests/test_security.py::test_wrong_code_persists_failed_attempts_and_fifth_valid_attempt_succeeds PASSED [ 54%]
  tests/test_security.py::test_five_failed_attempts_permanently_lock_out_token PASSED [ 56%]
  tests/test_security.py::test_wrong_sequence_and_inactive_workflow_rejected PASSED [ 59%]
  tests/test_security.py::test_cross_approver_code_mismatch_rejected_in_parallel_stage PASSED [ 61%]
  tests/test_security.py::test_replacement_magic_link_revokes_old_token_and_new_link_works PASSED [ 63%]
  tests/test_security.py::test_replacement_verification_code_invalidates_old_code_and_preserves_attempts PASSED [ 65%]
  tests/test_services.py::test_generate_magic_token_format_hash_and_randomness PASSED [ 68%]
  tests/test_services.py::test_hash_magic_token_is_deterministic_sha256_hex PASSED [ 70%]
  tests/test_services.py::test_generate_verification_code_format_hmac_and_randomness PASSED [ 72%]
  tests/test_services.py::test_generate_verification_code_preserves_leading_zeros PASSED [ 75%]
  tests/test_services.py::test_verify_code_valid_and_invalid_cases PASSED  [ 77%]
  tests/test_services.py::test_verify_code_uses_constant_time_compare_digest PASSED [ 79%]
  tests/test_services.py::test_verification_code_helpers_require_app_secret PASSED [ 81%]
  tests/test_services.py::test_send_email_dispatches_via_configured_smtp PASSED [ 84%]
  tests/test_services.py::test_send_email_uses_default_mailpit_settings PASSED [ 86%]
  tests/test_workflows.py::test_create_draft_workflow_with_dynamic_ordered_approvers PASSED [ 88%]
  tests/test_workflows.py::test_create_workflow_rejects_non_pdf_files PASSED [ 90%]
  tests/test_workflows.py::test_create_workflow_rejects_zero_or_invalid_approvers PASSED [ 93%]
  tests/test_workflows.py::test_list_and_get_workflows PASSED              [ 95%]
  tests/test_workflows.py::test_activate_workflow_creates_hashed_tokens_and_emails_stage_one PASSED [ 97%]
  tests/test_workflows.py::test_activate_workflow_rejects_missing_or_already_active PASSED [100%]

  ============================== 44 passed in 2.06s ==============================
  ```
- **Lessons Learned / Handoff:**
  - Centralizing lockout enforcement in `_get_valid_auth_token` keeps `GET /approve`, `POST /api/approve/request-code`, and `POST /api/approve/confirm` consistent and avoids rendering unusable approval forms in Cycle 4.
  - Ready for PR review/merge of `sarik/cycle-3`, `v0.3-progression-security` tag, and Cycle 4 handoff (Work Package 5: `app/services/pdf_service.py` using `import pymupdf` + ReportLab; Work Package 6: Jinja2 UI pages and `scripts/`).