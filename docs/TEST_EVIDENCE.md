# Test Evidence Log — HDR Sequential E-Approval Demonstrator

**Date:** 2026-12-10  
**Git Commit / Tag:** `main` @ `c77f38a` (no release tag cut yet)  
**Environment:** GitHub Actions `ubuntu-latest` runner, Python 3.12, FastAPI, PostgreSQL 16 service container, SMTP captured locally (no external mail). Target deployment environment: Ubuntu Desktop 24.04 LTS (VirtualBox 7.2) with Mailpit.  
**Executed By:** Natalie Dang

---

## 1. Automated Test Suite Results

**Command Executed:**

~~~bash
./scripts/test.sh
~~~

**Summary:**

* **Total Tests:** `58`
* **Passed:** `58`
* **Failed:** `0`
* **Skipped:** `0`

<details>
<summary>Raw pytest Output (pytest -v)</summary>

~~~text
============================= test session starts ==============================
platform linux -- Python 3.12.3, pytest-9.1.1, pluggy-1.6.0 -- /home/claude/mainrun/repo/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/claude/mainrun/repo
plugins: anyio-4.15.1
collecting ... collected 58 items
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
============================== 58 passed in 2.36s ==============================
~~~

</details>

---

## 2. Security Control Verification

| # | Control / Test Case | Expected Result | Verification Source | Status |
| --- | --- | --- | --- | --- |
| S1 | Magic Link hashing | Stored in `auth_tokens` as SHA-256 hash only; raw token absent from DB | `test_security.py` / DB check | [x] Pass |
| S2 | Six-digit code hashing | Stored as HMAC-SHA256 (`APP_SECRET`) and verified in constant time | `test_security.py` / DB check | [x] Pass |
| S3 | Expired Magic Link | Rejected (HTTP 400); no approval recorded | `test_security.py` | [x] Pass |
| S4 | Expired six-digit code | Rejected (HTTP 400); no approval recorded | `test_security.py` | [x] Pass |
| S5 | Single-use consumption | Replaying a consumed link or code is rejected (`consumed_at` set) | `test_security.py` | [x] Pass |
| S6 | Replacement link revocation | Issuing a new link sets `revoked_at` on the prior link; old link rejected | `test_security.py` | [x] Pass |
| S7 | Replacement code overwrite | Issuing a new code invalidates the old hash without resetting `failed_attempts` | `test_security.py` | [x] Pass |
| S8 | Five-attempt lockout | 5th failed guess triggers permanent lockout (HTTP 429); subsequent valid guesses blocked | `test_security.py` | [x] Pass |
| S9 | Sequence & workflow guards | Inactive workflow, wrong stage, or mismatched approver requests rejected | `test_approvals.py` | [x] Pass |
| S10 | Access-log & response hygiene | `?token=` and `?code=` masked as `[REDACTED]` in logs; no raw secrets in responses | Log inspection / `test_security.py` | [x] Pass |

**Log Masking Snippet:**

~~~text
INFO:     127.0.0.1:52496 - "GET /approve?token=[REDACTED] HTTP/1.1" 404 Not Found
INFO:     127.0.0.1:52500 - "GET /api/approve/pdf?token=[REDACTED] HTTP/1.1" 404 Not Found
INFO:     127.0.0.1:52512 - "GET /health HTTP/1.1" 200 OK
~~~

Captured from the Uvicorn access log while requesting a Magic Link URL that carried a raw
token. The token never reaches the log. The same masking is asserted in `test_logging.py`.

---

## 3. End-to-End 6-Persona UAT Walkthrough

**Scenario:** Single HDR PDF uploaded by Coordinator, routed through sequential and parallel stages using fictional personas and local Mailpit email capture.

Verified from two sources: the automated end-to-end run
`test_approvals.py::test_six_persona_sequential_and_parallel_demo_end_to_end`, which drives all
seven steps below, and the manual browser demo recorded in `docs/shapr/CYCLE_REVIEWS.md`
(Cycle 4), with screenshots and the certified PDF attached to PR #5.

| Step | Actor / Stage | Action Performed | Observed Result | Status |
| --- | --- | --- | --- | --- |
| 1 | Coordinator | Upload sample HDR PDF and create `draft` workflow (`WF-XXXX`) | Workflow saved in `workflows` table with status `draft`; 6 approvers attached; no email sent | [x] Pass |
| 2 | Coordinator | Add 6 fictional approvers across sequential and parallel stages, then activate | Status moves to `active`; re-activation refused (HTTP 400, order locked); Stage 1 set to `pending` and Stages 2–5 `waiting`; 1 Stage 1 Magic Link appears in Mailpit | [x] Pass |
| 3 | Stage 1 Approver | Open Magic Link in browser and view PDF without confirming | PDF renders cleanly (3 original pages, HTTP 200); status remains `pending` with `confirmed_at` empty; raw token not rendered into the page HTML | [x] Pass |
| 4 | Stage 1 Approver | Request six-digit code via Mailpit, enter code + typed full name, submit | Status moves to `approved`; typed name stored; timestamp recorded; both Stage 2 approvers move to `pending` and receive Magic Links | [x] Pass |
| 5 | Parallel Stage Approver A | Confirm approval while Parallel Stage Approver B has not yet confirmed | Approver A marked `approved`, Approver B still `pending`; Stage 3 remains `waiting`; zero Magic Links released | [x] Pass |
| 6 | Parallel Stage Approver B | Confirm approval via separate Magic Link and six-digit code | Parallel stage completes; Stage 3 moves to `pending` and receives exactly 1 Magic Link in Mailpit | [x] Pass |
| 7 | Final Stage Approver | Complete final confirmation | Workflow status moves to `completed` with `completed_at` set; final PDF generated as `WF-0001_approved.pdf` with the Approval Certificate as page 4 of 4 | [x] Pass |

---

## 4. Approval Certificate Verification

**Verified Output File:** `WF-0001_approved.pdf`

### Required Inclusions

* [x] Original uploaded PDF pages preserved unaltered
* [x] Standardised one-page Approval Certificate appended as final page
* [x] Document details (title / filename, workflow reference `WF-XXXX`)
* [x] Approver details (ordered stage, role, email, typed full name)
* [x] Confirmation details (UTC timestamps)
* [x] Standard approval method statement (Magic Link + email code, non-MFA / non-QES boundary)
* [x] Audit / transaction IDs (`auth_tokens.id`)
* [x] Privacy statement (no handwritten signature images collected or stored)

### Strict Exclusions

* [x] Zero raw Magic Link tokens
* [x] Zero full Magic Link URLs
* [x] Zero six-digit verification codes
* [x] Zero handwritten signature images

Exclusions are asserted programmatically in
`test_pdf.py::test_certificate_holds_no_raw_tokens_or_codes`, which keeps every raw token and
code issued during the run and checks that none appears in the extracted text of the final PDF.

**Supporting Screenshots (optional references):**

* `docs/screenshots/coordinator_dashboard.png` — attached to PR #5 (Cycle 4 manual browser demo)
* `docs/screenshots/approver_confirmation.png` — attached to PR #5
* `docs/screenshots/mailpit_inbox.png` — attached to PR #5
* `docs/screenshots/approval_certificate_sample.png` — attached to PR #5

---

## 5. Requirements Traceability Sign-Off

| Requirement Area | Evidence Reference | Sign-Off |
| --- | --- | --- |
| Workflow creation, dynamic stages, and locking | Section 1 (`test_approvals.py`), Section 3 (Steps 1–2) | [x] Verified |
| Magic Link review without recording approval | Section 1 (`test_pages.py`), Section 3 (Step 3) | [x] Verified |
| Six-digit code confirmation & stage progression | Section 1 (`test_approvals.py`), Section 3 (Steps 4–7) | [x] Verified |
| Cryptographic hashing, expiry, revocation, lockout & masking | Section 1 (`test_security.py`), Section 2 (S1–S10) | [x] Verified |
| Approval Certificate inclusions & strict exclusions | Section 1 (`test_pdf.py`), Section 4 | [x] Verified |
| Local-only execution (zero external emails, fictional data) | Section 1 (`./scripts/test.sh`), Mailpit capture in Section 3 | [x] Verified |

---

**Release check (completed 2026-12-11):** the VirtualBox OVA `CIS6501_Team1_EApproval.ova` was exported
from the completed VM (`main` at `7f8b445`) and imported on a different machine, where `./scripts/start.sh`
ran and `./scripts/test.sh` reported **58 passed**.
