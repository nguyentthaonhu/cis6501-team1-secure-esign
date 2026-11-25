# Feature Spec 03: Approval Certificate PDF

## Behaviour
- Triggered automatically after the final approver confirms.
- Appends a standardized **Approval Certificate** page to the end of the original uploaded PDF using PyMuPDF and/or ReportLab, saving the finalized PDF without altering the original pages.
- Generated strictly from PostgreSQL records.

## Required Fields on Certificate Page
1. **Document details:** Original filename, workflow reference (`WF-xxxx`), and completion status.
2. **Approver details:** Approval order (`order_number`), name, role, and nominated email address.
3. **Confirmation details:** Typed name, UTC confirmation timestamp, and approval status.
4. **Approval method:** `"Typed-name confirmation using a single-use Magic Link and a separate six-digit code delivered to the nominated email address"`
5. **Audit details:** Event or transaction identifier for each confirmation (e.g., token ID / approver ID).
6. **Privacy statement:** `"No handwritten-signature image was collected or stored"`

## Strict Exclusions
- Must NEVER contain raw Magic Link tokens, full Magic Link URLs, 6-digit verification codes, or handwritten-signature images.