# Feature Spec 01: Database & Coordinator Workflows

## Existing Tables (Already Migrated — Preserve Exact Names)
- `workflows`: `id`, `reference` (unique, e.g. `WF-0001`), `original_filename`, `pdf_path`, `status` (`draft`|`active`|`completed`|`cancelled`), `created_at`, `completed_at`
- `approvers`: `id`, `workflow_id` (FK), `order_number` (>=1, parallel allowed), `name`, `role`, `email` (unique per workflow), `status` (`waiting`|`pending`|`approved`), `typed_name`, `confirmed_at`

## New Table Required: `auth_tokens`
Add to `app/db/models.py` and generate an Alembic migration:
- `id` (PK)
- `approver_id` (FK -> `approvers.id`, `ondelete="CASCADE"`)
- `link_token_hash` (`String(64)`, SHA-256 hex, indexed)
- `code_hash` (`String(64)`, nullable, HMAC-SHA256 hex)
- `link_expires_at` (`DateTime(timezone=True)`)
- `code_expires_at` (`DateTime(timezone=True)`, nullable)
- `failed_attempts` (`Integer`, default `0`)
- `revoked_at` (`DateTime(timezone=True)`, nullable)
- `consumed_at` (`DateTime(timezone=True)`, nullable)
- `created_at` (`DateTime(timezone=True)`, default `utc_now`)

## Core Requirements
- Approvers must be stored dynamically as rows (never hard-coded).
- Support multiple approvers sharing the same `order_number` (parallel approval).
- `POST /api/workflows`: Create `draft` workflow, save uploaded PDF locally, store ordered approvers as `waiting`.
- `GET /api/workflows` & `GET /api/workflows/{workflow_id}`: Return workflow metadata and ordered approvers.
- `POST /api/workflows/{workflow_id}/activate`: Lock workflow (`status = "active"`), set lowest `order_number` approvers to `pending`, generate Magic Link(s), and send via Mailpit.
- Add a `client` fixture in `tests/conftest.py` overriding `get_db` with `db_session`.