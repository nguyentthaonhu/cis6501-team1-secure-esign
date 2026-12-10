# Feasibility Report — Secure Sequential E-Approval Demonstrator

CIS6501 Team 1 · Sarik Karmacharya · Natalie Dang · Nhu Nguyen · 10 December 2026

## Summary

The proposed workflow is feasible for HDR approvals within the limits of a local demonstrator. The team's demonstrator replaces pasted signature images with a single-use Magic Link, a six-digit email code and a typed full name, and appends an Approval Certificate to the original PDF.

- 58 of 58 automated tests pass, covering sequence control, parallel stages, expiry, single use, the five-attempt lockout and the certificate.
- The standard 6-person, 5-order scenario (parallel Order 2) passed all 7 steps of the UAT walkthrough in `docs/TEST_EVIDENCE.md`, both automated and in the browser.
- No signature image is collected or stored; links and codes are stored only as hashes.

Before real use, the school would need coordinator sign-on, an institutional email service, resend and cancel functions, and an institutional review.

## Background and scope

Staff currently paste images of their handwritten signatures into HDR forms, and a reusable image can be copied without the signatory's knowledge. **Study question:** is a lightweight internal sequential e-approval workflow technically and operationally feasible, and does it reduce reliance on stored signature images?

The demonstrator covers creating, activating and monitoring a workflow, approver review and confirmation, the Approval Certificate and local email capture. Legal e-signature certification, production deployment, university sign-on and workflow-manager authentication are out of scope.

## Approach

The team built a small, tested demonstrator in SHAPR cycles 0–4 (29 September to 8 December 2026) on the prescribed stack. AI was used for bounded tasks, and every change was verified by tests and pull-request review.

## Demonstrator

One local FastAPI application serves three pages: the Coordinator Dashboard (`/`), the Workflow Status page (`/workflows/{id}`) and the Approver Confirmation page (`/approve?token=…`). PostgreSQL stores workflows, ordered approvers and hashed tokens; Mailpit captures all email; ReportLab and PyMuPDF build the certificate. The approval flow is shown in the Appendix.

## Findings

| Question | Finding | Verdict |
| --- | --- | --- |
| Technical | All components built and integrated on the prescribed stack; runs offline in the VM; 58 of 58 tests pass locally and on GitHub Actions | Feasible |
| Privacy | Approval is a typed name plus a verified code; no signature image is collected; no token or code appears in the final PDF | Feasible |
| Security | Random links (SHA-256 hashed) and codes (HMAC-SHA256); 24-hour links and 5-minute codes; single use; lockout after 5 wrong codes; only the current order is emailed; tokens masked in logs | Feasible for a demonstrator |
| Operational | The coordinator needs one form, one Activate button and one status page; approvers need no account; the 6-person UAT walkthrough passed all 7 steps | Feasible; lacks resend, cancel and notifications |
| Development | Cycles 1–4 were completed in about two weeks with AI assistance; tests and reviews caught AI mistakes, such as tokens in access logs and a test using the wrong database | Effective with strict verification |

## Limitations

- **No workflow-manager authentication, by design**, so the demonstrator could focus on the approval workflow; acceptable only on a single local VM.
- **Not a legal electronic signature:** approval rests on inbox access and a typed name, with no non-repudiation.
- **The certificate is not cryptographically bound to the PDF**, so later changes to the file would not be detected.
- **No resend, cancel or edit after activation:** a lost link stops the workflow.
- **Local email and fictional data only:** Mailpit captures all email, and UAT used fictional personas run by the team rather than real coordinators or staff.

## Recommendations

1. Add university sign-on and role-based access for coordinators.
2. Connect an institutional email service.
3. Add resend, cancel, approver replacement and completion notifications.
4. Seal the final PDF with a document hash and an institutional digital signature.
5. Complete privacy, security, accessibility and records reviews, then pilot one HDR form with real staff.

## Conclusion

The study question is answered yes: the workflow is technically and operationally feasible and removes the need to store signature images, provided the identity, email and workflow-management gaps are closed before real use.

**Evidence in the VM** (`~/projects/secure-esign`): source code and Git history; tests in `tests/` (run `./scripts/test.sh`); `docs/TEST_EVIDENCE.md`; SHAPR records in `docs/shapr/`; the sample PDF in `sample_data/`; login and demonstration steps in `README_FIRST.md` on the Desktop.

## Appendix: approval flow

Each order is emailed only after every approver in the previous order has confirmed; the certificate is added after the last order.

```mermaid
flowchart TD
    A["Coordinator: upload PDF and list approvers by order"] --> B["Coordinator: activate (approval order locked)"]
    B --> C["System: email a Magic Link to each approver in the current order"]
    C --> D["Approver: open link and review the PDF (opening never approves)"]
    D --> E["Approver: request a six-digit code, then enter code and typed full name"]
    E --> F["System: check link, code, expiry, attempts and stage"]
    F --> G{"Whole order confirmed?"}
    G -- "no: parallel approvers still pending" --> D
    G -- yes --> H{"More orders to go?"}
    H -- "yes: next order" --> C
    H -- no --> I["System: append the Approval Certificate page"]
    I --> J["Coordinator: status Completed, download certified PDF"]
```
