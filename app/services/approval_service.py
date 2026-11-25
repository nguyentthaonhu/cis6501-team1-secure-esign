"""Business logic for approver Magic Link validation, verification codes, and confirmation."""
from datetime import datetime, timedelta
import os

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Approver, AuthToken, Workflow, utc_now
from app.services import auth_service, email_service, workflow_service


class ApprovalNotFoundError(Exception):
    """Raised when a submitted Magic Link token does not match any AuthToken."""


class ApprovalValidationError(Exception):
    """Raised when approver confirmation input fails validation."""


class ApprovalStateError(Exception):
    """Raised when a token, verification code, or workflow stage is not eligible."""


def _get_valid_auth_token(db: Session, raw_token: str) -> AuthToken:
    """Resolve and validate an active Magic Link token against DB state and UTC expiry."""
    token_hash = auth_service.hash_magic_token(raw_token)
    stmt = (
        select(AuthToken)
        .options(
            selectinload(AuthToken.approver)
            .selectinload(Approver.workflow)
            .selectinload(Workflow.approvers)
        )
        .where(AuthToken.link_token_hash == token_hash)
    )
    auth_token = db.scalars(stmt).first()
    if auth_token is None:
        raise ApprovalNotFoundError("Invalid approval link.")

    now = utc_now()
    if auth_token.revoked_at is not None:
        raise ApprovalStateError("Approval link has been revoked.")
    if auth_token.consumed_at is not None:
        raise ApprovalStateError("Approval link has already been used.")
    if auth_token.link_expires_at <= now:
        raise ApprovalStateError("Approval link has expired.")

    approver = auth_token.approver
    workflow = approver.workflow
    if workflow.status != "active" or approver.status != "pending":
        raise ApprovalStateError("This approval step is not currently active.")

    return auth_token


def get_approval_context(db: Session, raw_token: str) -> AuthToken:
    """Validate a Magic Link token and return its AuthToken context without mutating state."""
    return _get_valid_auth_token(db, raw_token)


def request_verification_code(db: Session, raw_token: str) -> datetime:
    """Generate a 6-digit code for a valid Magic Link, store its HMAC hash, and email it."""
    auth_token = _get_valid_auth_token(db, raw_token)
    max_attempts = int(os.getenv("MAX_CODE_ATTEMPTS", "5"))
    if auth_token.failed_attempts >= max_attempts:
        raise ApprovalStateError(
            "Maximum verification attempts exceeded for this approval link."
        )

    code_expiry_minutes = int(os.getenv("CODE_EXPIRY_MINUTES", "5"))
    code_expires_at = utc_now() + timedelta(minutes=code_expiry_minutes)
    raw_code, code_hash = auth_service.generate_verification_code()

    approver = auth_token.approver
    workflow = approver.workflow

    try:
        auth_token.code_hash = code_hash
        auth_token.code_expires_at = code_expires_at
        db.flush()

        subject = f"Verification Code for {workflow.reference}"
        body = (
            f"Hello {approver.name},\n\n"
            f"Your 6-digit verification code for document '{workflow.original_filename}' "
            f"(Reference: {workflow.reference}) is:\n\n"
            f"{raw_code}\n\n"
            f"This code expires in {code_expiry_minutes} minutes. "
            f"Enter it with your typed name to explicitly confirm your approval."
        )
        email_service.send_email(to_email=approver.email, subject=subject, body=body)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return code_expires_at


def confirm_approval(
    db: Session,
    raw_token: str,
    submitted_code: str,
    typed_name: str,
) -> AuthToken:
    """Validate link, 6-digit code, expiry, attempts, and typed name, then record approval."""
    cleaned_name = typed_name.strip()
    if not cleaned_name:
        raise ApprovalValidationError(
            "A non-empty typed_name is required to confirm approval."
        )

    auth_token = _get_valid_auth_token(db, raw_token)
    now = utc_now()
    max_attempts = int(os.getenv("MAX_CODE_ATTEMPTS", "5"))

    if auth_token.code_hash is None or auth_token.code_expires_at is None:
        raise ApprovalStateError(
            "No verification code has been requested for this link."
        )
    if auth_token.failed_attempts >= max_attempts:
        raise ApprovalStateError("Maximum verification attempts exceeded.")
    if auth_token.code_expires_at <= now:
        raise ApprovalStateError("Verification code has expired.")

    if not auth_service.verify_code(submitted_code, auth_token.code_hash):
        auth_token.failed_attempts += 1
        db.commit()
        raise ApprovalStateError("Invalid verification code.")

    approver = auth_token.approver
    workflow = approver.workflow
    outgoing_emails: list[tuple[str, str, str]] = []

    try:
        auth_token.consumed_at = now
        approver.status = "approved"
        approver.typed_name = cleaned_name
        approver.confirmed_at = now

        current_stage_approvers = [
            item
            for item in workflow.approvers
            if item.order_number == approver.order_number
        ]
        if all(item.status == "approved" for item in current_stage_approvers):
            later_waiting = [
                item
                for item in workflow.approvers
                if item.order_number > approver.order_number and item.status == "waiting"
            ]
            if later_waiting:
                next_order = min(item.order_number for item in later_waiting)
                next_stage_approvers = [
                    item for item in later_waiting if item.order_number == next_order
                ]
                outgoing_emails = workflow_service.prepare_stage_magic_links(
                    db, workflow, next_stage_approvers
                )
            elif all(item.status == "approved" for item in workflow.approvers):
                workflow.status = "completed"
                workflow.completed_at = now

        db.flush()

        for to_email, subject, body in outgoing_emails:
            email_service.send_email(to_email=to_email, subject=subject, body=body)

        db.commit()
    except Exception:
        db.rollback()
        raise

    return auth_token
