# FUNCTION_CONTRACTS.md — Secure Sequential E-Approval Demonstrator

> **Purpose:** Authoritative reference for agreed database tables/columns, HTTP route contracts, and core service function signatures. Read at the start of every task. Update only when routes, DB columns, or function signatures change — and always obtain user approval before altering an existing contract.

---

## 1. Database Schema Contracts (`app/db/models.py`)

### 1.1 `workflows` *(Implemented — Migrated)*
| Column | SQLAlchemy Type | Constraints / Default |
|---|---|---|
| `id` | `Mapped[int]` | Primary Key |
| `reference` | `Mapped[str]` (`String(20)`) | Unique (e.g., `WF-0001`) |
| `original_filename` | `Mapped[str]` (`String(255)`) | Not null |
| `pdf_path` | `Mapped[str]` (`String(500)`) | Not null |
| `status` | `Mapped[str]` (`String(20)`) | Default `"draft"`; `CHECK status IN ('draft', 'active', 'completed', 'cancelled')` (`ck_workflow_status`) |
| `created_at` | `Mapped[datetime]` (`DateTime(timezone=True)`) | Default `utc_now` |
| `completed_at` | `Mapped[datetime \| None]` (`DateTime(timezone=True)`) | Nullable |

- **Relationship:** `approvers: Mapped[list["Approver"]]` (`order_by="Approver.order_number"`, `cascade="all, delete-orphan"`).

### 1.2 `approvers` *(Implemented — Migrated)*
| Column | SQLAlchemy Type | Constraints / Default |
|---|---|---|
| `id` | `Mapped[int]` | Primary Key |
| `workflow_id` | `Mapped[int]` | `ForeignKey("workflows.id", ondelete="CASCADE")` |
| `order_number` | `Mapped[int]` | `CHECK order_number >= 1` (`ck_approver_order_positive`); shared values permitted for parallel approval |
| `name` | `Mapped[str]` (`String(120)`) | Not null |
| `role` | `Mapped[str]` (`String(120)`) | Not null |
| `email` | `Mapped[str]` (`String(254)`) | `UNIQUE (workflow_id, email)` (`uq_approver_email_per_workflow`) |
| `status` | `Mapped[str]` (`String(20)`) | Default `"waiting"`; `CHECK status IN ('waiting', 'pending', 'approved')` (`ck_approver_status`) |
| `typed_name` | `Mapped[str \| None]` (`String(120)`) | Nullable |
| `confirmed_at` | `Mapped[datetime \| None]` (`DateTime(timezone=True)`) | Nullable |

- **Relationships:** `workflow: Mapped[Workflow]`; `auth_tokens: Mapped[list["AuthToken"]]` (`cascade="all, delete-orphan"`).

### 1.3 `auth_tokens` *(Implemented — Migrated)*
| Column | SQLAlchemy Type | Constraints / Default |
|---|---|---|
| `id` | `Mapped[int]` | Primary Key (audit event/transaction ID) |
| `approver_id` | `Mapped[int]` | `ForeignKey("approvers.id", ondelete="CASCADE")` |
| `link_token_hash` | `Mapped[str]` (`String(64)`) | Indexed; SHA-256 hex digest of raw Magic Link token |
| `code_hash` | `Mapped[str \| None]` (`String(64)`) | Nullable; HMAC-SHA256 hex digest of 6-digit code |
| `link_expires_at` | `Mapped[datetime]` (`DateTime(timezone=True)`) | Not null; UTC expiry for Magic Link |
| `code_expires_at` | `Mapped[datetime \| None]` (`DateTime(timezone=True)`) | Nullable; UTC expiry for 6-digit code |
| `failed_attempts` | `Mapped[int]` | Default `0` (locks at `MAX_CODE_ATTEMPTS`, default `5`) |
| `revoked_at` | `Mapped[datetime \| None]` (`DateTime(timezone=True)`) | Nullable; set when superseded by replacement link/code |
| `consumed_at` | `Mapped[datetime \| None]` (`DateTime(timezone=True)`) | Nullable; set upon explicit approval confirmation |
| `created_at` | `Mapped[datetime]` (`DateTime(timezone=True)`) | Default `utc_now` |

---

## 2. HTTP Route Contracts

### 2.1 System & UI Routes
| Method | Route | Status | Responsibility |
|---|---|---|---|
| `GET` | `/health` | **Implemented** | Returns `{"status": "ok"}`. |
| `GET` | `/` | **Implemented** | Coordinator dashboard (`app/routes/pages.py`, `dashboard.html` + `static/js/dashboard.js`): list workflows, create draft workflow (PDF + dynamic approvers), activate draft — all via the `/api/workflows*` JSON API. |
| `GET` | `/workflows/{workflow_id}` | **Implemented** | Coordinator status page (`app/routes/pages.py`, `workflow_status.html` + `static/js/workflow_status.js`): per-order progress incl. parallel approvers, UTC timestamps, original PDF preview, finalized PDF download. `404` HTML page for unknown IDs. |
| `GET` | `/approve?token={raw_token}` | **Implemented (JSON + HTML)** | Approver review route (`app/routes/approvals.py`): validates token/expiry/stage/lockout (`404` unknown, `400` invalid/revoked/consumed/expired/inactive, `429` locked out). Content negotiation: `Accept: text/html` (browsers) renders `approve.html` or a friendly error page with the same status codes; any other `Accept` (API clients, `pytest`) returns the unchanged JSON approval context. Raw token never rendered into HTML. **Never records approval.** |
| `GET` | `/static/*` | **Implemented** | Self-contained CSS, JS and SVG icons (`app/static/`), no external CDNs. |

### 2.2 Workflow Coordinator API (`app/routes/workflows.py`)
| Method | Route | Status | Responsibility |
|---|---|---|---|
| `POST` | `/api/workflows` | **Implemented** | Create `draft` workflow (`multipart/form-data`: `file` PDF + JSON `approvers` form field), store uploaded PDF locally (`storage/uploads/`), persist ordered approvers as `waiting`. |
| `GET` | `/api/workflows` | **Implemented** | Return JSON list of workflows with summary counts and ordered approvers. |
| `GET` | `/api/workflows/{workflow_id}` | **Implemented** | Return full workflow metadata and ordered approvers. |
| `POST` | `/api/workflows/{workflow_id}/activate` | **Implemented** | Set workflow `status = "active"`, set lowest `order_number` approvers to `pending`, generate Magic Link(s), send via Mailpit. |
| `GET` | `/api/workflows/{workflow_id}/pdf` | **Implemented** | Serve the original uploaded PDF inline (`application/pdf`, `Content-Disposition: inline`) for preview (`404` if workflow or file missing). |
| `GET` | `/api/workflows/{workflow_id}/pdf/certified` | **Implemented** | Serve the certified PDF as an attachment (`{reference}_approved.pdf`), building it on demand if missing (`409` until `status == "completed"`, `404` if workflow or source PDF missing). |

### 2.3 Approver Authentication & Confirmation API (`app/routes/approvals.py`)
| Method | Route | Status | Responsibility |
|---|---|---|---|
| `POST` | `/api/approve/request-code` | **Implemented** | Validate active link (`404` unknown, `400` invalid/revoked/consumed/expired/inactive, `429` locked out), generate 6-digit code, store HMAC-SHA256 hash + expiry (`CODE_EXPIRY_MINUTES`) replacing any prior code in place while preserving cumulative `failed_attempts`, email via Mailpit. |
| `POST` | `/api/approve/confirm` | **Implemented** | Validate link, code, expiry, attempt limit (`< MAX_CODE_ATTEMPTS`; `429` once locked), active stage (`status == "pending"`), and non-empty `typed_name` (`422` if blank); persist `failed_attempts += 1` on mismatch (`400`); consume token; record approval; advance to next waiting `order_number` once all parallel peers confirm, or complete workflow and trigger `generate_certificate(workflow)` when all approvers are approved. |
| `GET` | `/api/approve/pdf?token={raw_token}` | **Implemented** | Validate active Magic Link (`404` unknown or PDF missing on disk, `400` invalid/revoked/consumed/expired/inactive, `429` locked out) and serve the original PDF inline (`application/pdf`) for review. **Never records approval.** |

---

## 3. Core Service & Utility Function Signatures

### 3.1 Database & Time Helpers *(Implemented)*
- `app/db/database.py`:
  - `get_db()` (yields `Session`) — FastAPI dependency yielding a SQLAlchemy `Session` and closing it in `finally`.
- `app/db/models.py`:
  - `utc_now() -> datetime` — Returns timezone-aware `datetime.now(timezone.utc)`.

### 3.2 Cryptography & Auth Service (`app/services/auth_service.py`) *(Implemented)*
- `hash_magic_token(raw_token: str) -> str` — Returns the SHA-256 hex digest of a raw Magic Link token for deterministic DB lookup.
- `generate_magic_token() -> tuple[str, str]` — Returns `(raw_token, sha256_hex_hash)`.
- `generate_verification_code() -> tuple[str, str]` — Returns `(six_digit_code, hmac_sha256_hex_hash)` keyed with `APP_SECRET`.
- `verify_code(submitted_code: str, stored_hash: str) -> bool` — Constant-time HMAC comparison via `hmac.compare_digest`.

### 3.3 Local Email Service (`app/services/email_service.py`) *(Implemented)*
- `send_email(to_email: str, subject: str, body: str) -> None` — Sends email via `smtplib.SMTP(SMTP_HOST, SMTP_PORT)` using `MAIL_FROM`. Isolated for `pytest` monkeypatching.

### 3.4 PDF Certificate Service (`app/services/pdf_service.py`) *(Implemented — Cycle 4 WP5)*
- `build_certificate_pdf(workflow_data: dict) -> bytes` — Builds and returns raw bytes of a one-page A4 Approval Certificate PDF via ReportLab from plain workflow data (scales typography automatically to fit one page; decoupled from SQLAlchemy).
- `append_approval_certificate(input_pdf_path: str, output_pdf_path: str, workflow_data: dict) -> str` — Decoupled from SQLAlchemy; generates the one-page Approval Certificate via `build_certificate_pdf` and appends it to a copy of the original PDF via PyMuPDF (`import pymupdf`) without modifying original pages. Returns `output_pdf_path`.

### 3.5 Workflow Service (`app/services/workflow_service.py`) *(Implemented)*
- `create_workflow(db: Session, original_filename: str, pdf_bytes: bytes, approvers_data: list[ApproverSpec], upload_dir: Path | None = None) -> Workflow` — Validates `.pdf` extension + `%PDF-` header and approver list, stores PDF locally under `UPLOAD_DIR` (default `storage/uploads/`), assigns sequential `WF-XXXX` reference, persists `draft` workflow and `waiting` approvers, and cleans up disk file on DB error.
- `list_workflows(db: Session) -> list[Workflow]` — Returns workflows newest-first with eager-loaded ordered approvers.
- `get_workflow(db: Session, workflow_id: int) -> Workflow` — Returns workflow with ordered approvers or raises `WorkflowNotFoundError`.
- `prepare_stage_magic_links(db: Session, workflow: Workflow, approvers: list[Approver]) -> list[tuple[str, str, str]]` — Transitions stage approver(s) to `pending`, revokes any prior unconsumed/unrevoked tokens, stages fresh SHA-256 `AuthToken` rows with `LINK_EXPIRY_MINUTES` UTC expiry, and returns `(to_email, subject, body)` payloads for atomic dispatch.
- `issue_magic_link(db: Session, workflow: Workflow, approver: Approver) -> AuthToken` — Validates `active` workflow and `pending` approver, revokes prior active tokens (`revoked_at = utc_now()`), creates a fresh hashed `AuthToken`, dispatches `{BASE_URL}/approve?token=...` via `email_service.send_email`, and commits atomically.
- `activate_workflow(db: Session, workflow_id: int) -> Workflow` — Locks `draft` workflow to `active`, delegates lowest `order_number` approver(s) to `prepare_stage_magic_links`, and dispatches Magic Link emails atomically.

### 3.6 Approval Service (`app/services/approval_service.py`) *(Implemented)*
- Exceptions: `ApprovalNotFoundError` (`404`), `ApprovalValidationError` (`422`), `ApprovalStateError` (`400`), `ApprovalLockedError` (`429`).
- `get_approval_context(db: Session, raw_token: str) -> AuthToken` — Validates Magic Link hash, unrevoked/unconsumed/unexpired (UTC) state, `active` workflow, `pending` approver, and `failed_attempts < MAX_CODE_ATTEMPTS` without mutating DB state.
- `request_verification_code(db: Session, raw_token: str) -> datetime` — Validates link & attempt limit, overwrites HMAC-SHA256 `code_hash` + `code_expires_at` (`CODE_EXPIRY_MINUTES` UTC) in place while preserving cumulative `failed_attempts`, emails 6-digit code via `email_service.send_email`, and returns `code_expires_at`.
- `finalized_pdf_path(workflow: Workflow) -> Path` — Returns `{FINALIZED_DIR}/{workflow.reference}_approved.pdf` (default `storage/finalized/`).
- `build_certificate_data(workflow: Workflow) -> dict` — Converts ORM `Workflow`, ordered `Approver` rows, and consumed `AuthToken` audit IDs into the plain dict expected by `pdf_service`.
- `generate_certificate(workflow: Workflow) -> Path` — Generates and writes the certified PDF via `pdf_service.append_approval_certificate` if not already on disk, returning its `Path`.
- `confirm_approval(db: Session, raw_token: str, submitted_code: str, typed_name: str) -> AuthToken` — Validates non-empty `typed_name`, active unlocked link, code expiry, and `auth_service.verify_code`; commits `failed_attempts += 1` on mismatch; consumes token, marks approver `approved`, atomically unlocks and emails the next waiting `order_number` once all parallel peers confirm, or completes the workflow and calls `generate_certificate(workflow)` when all approvers are approved.

### 3.7 Browser Pages & Templating (`app/templating.py`, `app/routes/pages.py`) *(Implemented — Cycle 4 WP6)*
- `templating.templates` — shared `Jinja2Templates` (autoescape on) for `app/templates/`; `templating.STATIC_DIR` mounted at `/static`.
- `templating.format_utc(value: datetime | None) -> str` — Jinja filter `utc`, renders `08 Oct 2026, 00:42 UTC`.
- `pages.dashboard_page(request: Request) -> HTMLResponse` — `GET /`.
- `pages.workflow_status_page(workflow_id: int, request: Request, db: Session) -> HTMLResponse` — `GET /workflows/{workflow_id}`.
- `approvals._wants_html(request: Request) -> bool` — `True` when `Accept` contains `text/html`.

---

## 4. Non-Negotiable Contract Invariants
1. **No Signature Images:** Never collect, accept, or store handwritten signature images anywhere in APIs, DB, filesystem, or PDFs.
2. **Zero Secret Leakage:** Raw Magic Link tokens and 6-digit verification codes must never be stored in PostgreSQL, written to logs, or rendered on the Approval Certificate PDF.
3. **Explicit Confirmation Only:** Opening a Magic Link, requesting a code, or validating a code alone must never transition an approver to `approved`.
4. **Timezone Safety:** All timestamps stored and compared must be timezone-aware UTC (`utc_now()`).
5. **Approval Certificate Fields:** Must contain document details, approver details, confirmation details, standard approval method statement, audit IDs (`auth_tokens.id` / `approvers.id`), and privacy statement (`"No handwritten-signature image was collected or stored"`).
