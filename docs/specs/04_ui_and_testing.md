# Feature Spec 04: UI, Demo Scenario & Security Test Suite

## Jinja2 Pages (HTML + CSS + Vanilla JS)
1. **Coordinator Dashboard (`/`):** List workflows, create new workflow (PDF upload + dynamic add/remove approver rows with order numbers), activate draft workflow.
2. **Coordinator Status Page (`/workflows/{id}`):** Live progress per order (including parallel approvers), timestamps, link to view original PDF, and download button for finalized PDF with Approval Certificate.
3. **Approver Confirmation Page (`/approve?token=...`):** Displays PDF preview/link, approver details, link expiry, Step 1 button ("Email me a code"), Step 2 inputs (6-digit code + typed full name), and "Confirm Approval" button.

## Standard 6-Persona Demo Scenario (Fictional Data Only)
- Order 1: Alex Student (`an_applicant@g2mail.com`, Applicant)
- Order 2 (Parallel): Dr Michael Chan (`m.chan@uni2sq.edu.au`, Principal supervisor) & Dr David Farmer (`d.farmer@uni2sq.edu.au`, Associate supervisor)
- Order 3: Prof Park Kim (`p.kim@uni2sq.edu.au`, HDR coordinator)
- Order 4: Dr Rowan Goodwin (`r.goodwin@uni2sq.edu.au`, Head of Macro Area)
- Order 5: Prof Arthur Hadley (`a.hadley@uni2sq.edu.au`, Associate Head (Research))

## Mandatory `pytest` Security & Workflow Test Cases
1. Valid sequential + parallel approval run (Order 2 waits for both supervisors before unlocking Order 3).
2. Expired Magic Link rejected; expired 6-digit code rejected.
3. Already-used (consumed) link and code rejected.
4. Wrong verification code increments `failed_attempts` and rejects.
5. 5-attempt limit locks out further attempts even if correct code is later supplied.
6. Wrong-sequence attempt (approver at later order) rejected.
7. Replacement link/code revokes the earlier value.
8. Approval Certificate contains all 6 required fields and zero raw tokens/codes.

## Repeatable Scripts (`scripts/`)
- `start.sh`: Activates `.venv`, runs migrations, starts Mailpit and Uvicorn.
- `test.sh`: Runs `pytest -v`.
- `reset.sh`: Drops/recreates `esign_db`, runs `alembic upgrade head`, clears uploaded/generated PDFs.