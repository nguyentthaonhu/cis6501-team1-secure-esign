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

## Cycle 4 — PDF Approval Certificate & Browser UI (Completed 2026-12-08)
- **Objective:** Append a 1-page Approval Certificate to the original PDF when a workflow completes and add PDF preview/download endpoints (Work Package 5, Natalie Dang), and build the three Jinja2 browser pages so coordinators and approvers can use the app in a browser instead of raw API calls (Work Package 6, Nhu Nguyen).
- **Work Completed:**
  - **WP5 — PDF & Approval Certificate (Natalie Dang, PR #4, merged `31b0705`):** Added `app/services/pdf_service.py` to build the Approval Certificate page and append it after the untouched original pages when the final approval is recorded. Added `GET /api/workflows/{workflow_id}/pdf`, `GET /api/workflows/{workflow_id}/pdf/certified` (`409` until the workflow is completed) and `GET /api/approve/pdf?token=...`. Added 7 tests in `tests/test_pdf.py` and a GitHub Actions workflow (`.github/workflows/tests.yml`) that runs the suite on every push.
  - **WP6 — Browser UI (Nhu Nguyen, PR #5, `bbe4f03`):** Added `app/templating.py` and `app/routes/pages.py` with the Coordinator Dashboard (`GET /`: list workflows, create a draft with PDF upload and dynamic/parallel approver rows, "Load demo approvers", activate) and the Coordinator Status page (`GET /workflows/{workflow_id}`: stage-by-stage progress incl. parallel approvers, typed names, UTC timestamps, 5 s auto-refresh, PDF preview, certified PDF download).
  - Added the Approver Confirmation page to `GET /approve?token=...` using content negotiation (`Accept: text/html` renders Jinja2; API clients and tests keep the unchanged JSON): Step 1 "Email me a code", Step 2 six-digit code + typed full name, "Confirm approval", and friendly expired/used/replaced/not-your-turn/locked states.
  - Added 5 templates in `app/templates/` and self-contained assets in `app/static/` (CSS, 4 JS files, SVG icons; no CDNs, so the pages work offline in the OVA). Raw tokens are never rendered into HTML, and approver pages send `Referrer-Policy: no-referrer` and `Cache-Control: no-store`. Added 7 tests in `tests/test_pages.py`.
  - **Integration:** Merged `main` (with #4) into `nhu/cycle-4-ui` (`c8ffb91`). The only conflict was the import block at the top of `app/routes/approvals.py`, resolved by keeping both sides (`os`, `Path`, `Request`, `FileResponse`). No new packages or migrations.
  - Updated SHAPR records (`CURRENT_STATE.md`, `FUNCTION_CONTRACTS.md`, `DECISION_LOG.md`, `QUICK_CAPTURE.md`, `TEAM_ALLOCATION.md`, `CYCLE_REVIEWS.md`).
- **Manual Browser Evidence:** Ran the full 5-order, 6-persona demo to completion via `./scripts/start.sh` with a fictional 2-page demo form: create draft → activate → Magic Links and six-digit codes via Mailpit → one wrong-code attempt → Order 3 unlocked only after both supervisors in Order 2 confirmed → PDF preview on the status and approver pages → certified PDF downloaded with the original pages unchanged and the Approval Certificate (all 6 approvers) as the last page. Screenshots and the certified PDF are attached to PR #5.
- **Test Evidence:** Verified via `./scripts/test.sh` (GitHub Actions check also green on PR #5):
  ```text
  tests/test_approvals.py::test_single_approver_vertical_slice_end_to_end PASSED [  1%]
  tests/test_approvals.py::test_get_approve_rejects_invalid_revoked_and_expired_tokens PASSED [  3%]
  tests/test_approvals.py::test_confirm_rejects_wrong_code_expired_code_and_blank_typed_name PASSED [  5%]
  tests/test_approvals.py::test_six_persona_sequential_and_parallel_demo_end_to_end PASSED [  6%]
  tests/test_approvals.py::test_non_contiguous_order_numbers_progress_sequentially PASSED [  8%]
  tests/test_approvals.py::test_stage_advancement_rolls_back_if_next_stage_email_fails PASSED [ 10%]
  tests/test_health.py::test_health_returns_ok PASSED                      [ 12%]
  tests/test_logging.py::test_redact_sensitive_query_params_masks_token_and_code PASSED [ 13%]
  tests/test_logging.py::test_uvicorn_access_logger_redacts_magic_link_token_with_access_formatter PASSED [ 15%]
  tests/test_models.py::test_new_workflow_starts_as_draft PASSED           [ 17%]
  tests/test_models.py::test_approvers_are_returned_in_order_including_parallel PASSED [ 18%]
  tests/test_models.py::test_same_email_cannot_be_added_twice_to_one_workflow PASSED [ 20%]
  tests/test_models.py::test_order_number_must_be_at_least_one PASSED      [ 22%]
  tests/test_models.py::test_unknown_status_is_rejected PASSED             [ 24%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_approvers PASSED [ 25%]
  tests/test_models.py::test_auth_token_creation_defaults_and_nullable_fields PASSED [ 27%]
  tests/test_models.py::test_auth_token_bidirectional_relationship_with_approver PASSED [ 29%]
  tests/test_models.py::test_deleting_an_approver_deletes_its_auth_tokens PASSED [ 31%]
  tests/test_models.py::test_deleting_a_workflow_deletes_its_auth_tokens PASSED [ 32%]
  tests/test_models.py::test_auth_tokens_link_token_hash_is_indexed PASSED [ 34%]
  tests/test_pages.py::test_dashboard_page_renders_html_shell PASSED       [ 36%]
  tests/test_pages.py::test_static_assets_are_served PASSED                [ 37%]
  tests/test_pages.py::test_workflow_status_page_renders_for_existing_workflow PASSED [ 39%]
  tests/test_pages.py::test_workflow_status_page_returns_404_page_for_unknown_workflow PASSED [ 41%]
  tests/test_pages.py::test_approve_page_renders_html_for_browsers_without_token_or_approval PASSED [ 43%]
  tests/test_pages.py::test_approve_json_contract_unchanged_for_api_clients PASSED [ 44%]
  tests/test_pages.py::test_approve_page_shows_friendly_error_states PASSED [ 46%]
  tests/test_pdf.py::test_append_certificate_adds_one_page_and_leaves_the_original_untouched PASSED [ 48%]
  tests/test_pdf.py::test_certificate_page_contains_every_required_field_group PASSED [ 50%]
  tests/test_pdf.py::test_certificate_holds_no_raw_tokens_or_codes PASSED  [ 51%]
  tests/test_pdf.py::test_original_pdf_route_serves_the_upload PASSED      [ 53%]
  tests/test_pdf.py::test_certified_pdf_route_is_409_until_the_workflow_completes PASSED [ 55%]
  tests/test_pdf.py::test_certified_pdf_route_downloads_after_completion PASSED [ 56%]
  tests/test_pdf.py::test_approver_pdf_route_serves_document_then_rejects_a_consumed_link PASSED [ 58%]
  tests/test_security.py::test_expired_magic_link_rejected_across_all_endpoints PASSED [ 60%]
  tests/test_security.py::test_expired_verification_code_and_missing_code_rejected PASSED [ 62%]
  tests/test_security.py::test_consumed_magic_link_and_code_cannot_be_reused PASSED [ 63%]
  tests/test_security.py::test_wrong_code_persists_failed_attempts_and_fifth_valid_attempt_succeeds PASSED [ 65%]
  tests/test_security.py::test_five_failed_attempts_permanently_lock_out_token PASSED [ 67%]
  tests/test_security.py::test_wrong_sequence_and_inactive_workflow_rejected PASSED [ 68%]
  tests/test_security.py::test_cross_approver_code_mismatch_rejected_in_parallel_stage PASSED [ 70%]
  tests/test_security.py::test_replacement_magic_link_revokes_old_token_and_new_link_works PASSED [ 72%]
  tests/test_security.py::test_replacement_verification_code_invalidates_old_code_and_preserves_attempts PASSED [ 74%]
  tests/test_services.py::test_generate_magic_token_format_hash_and_randomness PASSED [ 75%]
  tests/test_services.py::test_hash_magic_token_is_deterministic_sha256_hex PASSED [ 77%]
  tests/test_services.py::test_generate_verification_code_format_hmac_and_randomness PASSED [ 79%]
  tests/test_services.py::test_generate_verification_code_preserves_leading_zeros PASSED [ 81%]
  tests/test_services.py::test_verify_code_valid_and_invalid_cases PASSED  [ 82%]
  tests/test_services.py::test_verify_code_uses_constant_time_compare_digest PASSED [ 84%]
  tests/test_services.py::test_verification_code_helpers_require_app_secret PASSED [ 86%]
  tests/test_services.py::test_send_email_dispatches_via_configured_smtp PASSED [ 87%]
  tests/test_services.py::test_send_email_uses_default_mailpit_settings PASSED [ 89%]
  tests/test_workflows.py::test_create_draft_workflow_with_dynamic_ordered_approvers PASSED [ 91%]
  tests/test_workflows.py::test_create_workflow_rejects_non_pdf_files PASSED [ 93%]
  tests/test_workflows.py::test_create_workflow_rejects_zero_or_invalid_approvers PASSED [ 94%]
  tests/test_workflows.py::test_list_and_get_workflows PASSED              [ 96%]
  tests/test_workflows.py::test_activate_workflow_creates_hashed_tokens_and_emails_stage_one PASSED [ 98%]
  tests/test_workflows.py::test_activate_workflow_rejects_missing_or_already_active PASSED [100%]
  ============================== 58 passed in 4.13s ==============================
  ```
- **Lessons Learned / Handoff:**
  - Two branches that edit the same import block conflict predictably. Test-merging the other open branch locally before opening the PR let us record the exact resolution in advance (`QUICK_CAPTURE.md`).
  - `scripts/start.sh` runs Mailpit with in-memory storage, so stopping the app clears the inbox, and unused Magic Links cannot be recovered (only token hashes are stored). Run each browser demo in a single session.
  - Headless browser automation cannot render PDFs inside an `<iframe>`, so the PDF preview must be checked manually in Firefox.
  - Ready to merge `nhu/cycle-4-ui` -> `main` after approvals from both reviewers, tag the Cycle 4 release, and begin Cycle 5 (Work Package 7: test evidence, README and OVA release).
## Cycle 5 — Test Evidence, Documentation & Release OVA (Completed 2026-12-11)
- **Objective:** Record the final test and UAT evidence, complete the feasibility report and user documentation, and build and verify the release OVA for submission (Work Package 7: Natalie Dang lead; Nhu Nguyen OVA; Sarik Karmacharya documentation and review).
- **Work Completed:**
  - **Test evidence (Natalie Dang, PR #8, merged `3c95c6c`):** Added `docs/TEST_EVIDENCE.md` with the full 58-test run, security checks S1–S10, the 6-persona browser UAT walkthrough and the Approval Certificate checklist.
  - **Feasibility report and sample data (Nhu Nguyen, PR #9, merged `31128c3`):** Added `docs/FEASIBILITY_REPORT.md` and the fictional sample PDF `sample_data/Confirmation_of_Candidature_AStudent.pdf` used in the demo.
  - **Documentation (Sarik Karmacharya, PRs #10 and #11, merged `cd5d97d` and `7f8b445`):** Updated the `README.md` status table and docs index and the SHAPR records, added `README_FIRST.md` (login, start/test/reset commands and the 10-minute demo procedure), and corrected the Ubuntu password in `README_FIRST.md` to match the VM.
  - **Release OVA (Nhu Nguyen, with Sarik Karmacharya):** Took a VirtualBox snapshot and a full clone as backups, pulled `main` (`7f8b445`), ran `./scripts/test.sh` (58 passed), reset the demo data, placed `README_FIRST.md` on the Desktop, and removed personal data and credentials (GitHub CLI and JetBrains access revoked, Git credentials, keyrings and SSH keys removed, personal JetBrains licence and AI-agent settings removed, browser profile, downloads, screenshots and shell history cleared, generic display name and no global Git identity). Exported `CIS6501_Team1_EApproval.ova` (OVF 1.0, manifest, MAC addresses stripped) from the powered-off VM.
- **Release Evidence:** The OVA was imported on a different machine with new MAC addresses. Logged in as `team1`, found `README_FIRST.md` on the Desktop, started the app with `./scripts/start.sh` (dashboard at `http://localhost:8000`, Mailpit at `http://localhost:8025`) and ran `./scripts/test.sh`: **58 passed**.
- **Lessons Learned / Handoff:**
  - A pre-export checklist matters: the VM still held a GitHub CLI login, a JetBrains account with a personal licence, and the personal name in the account display name and global Git config, none of which showed up in `git status`.
  - Export and import each take close to an hour, so documentation changes made after the export (such as this entry) are not inside the OVA. Its repository ends at `7f8b445`.
  - The sample PDF is reached from `README_FIRST.md` (`~/projects/secure-esign/sample_data/`). Placing a copy on the Desktop would make the demo slightly quicker and is a small improvement for a future release.
