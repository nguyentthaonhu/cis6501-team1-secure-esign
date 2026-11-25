# Feature Spec 02: Magic Links, 6-Digit Codes & Sequence Control

## Cryptography & Storage
- **Magic Link token:** `raw_token = secrets.token_urlsafe(32)` -> store `hashlib.sha256(raw_token.encode()).hexdigest()`.
- **6-digit code:** `code = f"{secrets.randbelow(1_000_000):06d}"` -> store `hmac.new(os.environ["APP_SECRET"].encode(), code.encode(), hashlib.sha256).hexdigest()`.
- Email address is NOT encoded in the token; link hashes map to the `approvers` row in PostgreSQL.
- Send both Magic Link (`{BASE_URL}/approve?token={raw_token}`) and 6-digit code via Mailpit SMTP (`SMTP_HOST`, `SMTP_PORT`) to the approver's stored email.

## Security & State Rules
- **Configurable limits (`.env`):** `LINK_EXPIRY_MINUTES` (default 1440), `CODE_EXPIRY_MINUTES` (default 5), `MAX_CODE_ATTEMPTS` (default 5).
- **Explicit confirmation only:** Opening the link, requesting a code, or validating a code alone must NEVER record approval.
- **Validation on `POST /api/approve/confirm`:**
  1. Link hash exists, not revoked, not consumed, not expired.
  2. Approver's `status == "pending"` (currently active `order_number` only).
  3. Code hash matches (constant-time `hmac.compare_digest`), not expired, `failed_attempts < 5`.
  4. Non-empty `typed_name` provided.
  - On wrong code: increment `failed_attempts`; reject permanently once `failed_attempts >= 5`.
  - On replacement link/code request: set `revoked_at` on any earlier active token/code.
  - On success: set `consumed_at`, set approver `status = "approved"`, save `typed_name` and `confirmed_at` (UTC).

## Sequential & Parallel Progression
- After an approver confirms, check if **all** approvers at the current `order_number` have `status == "approved"`.
- If yes and a higher `order_number` exists: set all approvers at the next `order_number` to `pending` and send each a fresh Magic Link.
- If no higher `order_number` exists: mark workflow `completed`, set `completed_at`, and trigger Approval Certificate generation.