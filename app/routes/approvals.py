"""Approver authentication and explicit confirmation endpoints."""
from datetime import datetime, timedelta
import hashlib
import os

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.database import get_db
from app.db.models import Approver, AuthToken, Workflow, utc_now
from app.services import auth_service, email_service

router = APIRouter(tags=["approvals"])


class RequestCodePayload(BaseModel):
    """Payload to request a 6-digit verification code for an active Magic Link."""

    token: str = Field(min_length=1)


class ConfirmApprovalPayload(BaseModel):
    """Payload to explicitly confirm approval with a 6-digit code and typed name."""

    token: str = Field(min_length=1)
    code: str = Field(min_length=1)
    typed_name: str = Field(min_length=1, max_length=120)


class ApprovalContextResponse(BaseModel):
    """Read-only workflow and approver context displayed on Magic Link review."""

    workflow_id: int
    workflow_reference: str
    original_filename: str
    workflow_status: str
    approver_id: int
    approver_name: str
    approver_role: str
    approver_email: str
    order_number: int
    approver_status: str
    link_expires_at: datetime


class RequestCodeResponse(BaseModel):
    """Response confirming a verification code was dispatched without exposing it."""

    message: str
    code_expires_at: datetime


class ConfirmApprovalResponse(BaseModel):
    """Response confirming explicit approval recording and current workflow status."""

    workflow_id: int
    workflow_reference: str
    workflow_status: str
    completed_at: datetime | None
    approver_id: int
    approver_status: str
    typed_name: str
    confirmed_at: datetime


def _hash_magic_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _get_valid_auth_token(db: Session, raw_token: str) -> AuthToken:
    """Resolve and validate an active Magic Link token against DB state and UTC expiry."""
    token_hash = _hash_magic_token(raw_token)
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
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid approval link.",
        )

    now = utc_now()
    if auth_token.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Approval link has been revoked.",
        )
    if auth_token.consumed_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Approval link has already been used.",
        )
    if auth_token.link_expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Approval link has expired.",
        )

    approver = auth_token.approver
    workflow = approver.workflow
    if workflow.status != "active" or approver.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This approval step is not currently active.",
        )

    return auth_token


@router.get("/approve", response_model=ApprovalContextResponse)
def get_approval_page(
    token: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> ApprovalContextResponse:
    """Validate a Magic Link and return read-only approval context without approving."""
    auth_token = _get_valid_auth_token(db, token)
    approver = auth_token.approver
    workflow = approver.workflow

    return ApprovalContextResponse(
        workflow_id=workflow.id,
        workflow_reference=workflow.reference,
        original_filename=workflow.original_filename,
        workflow_status=workflow.status,
        approver_id=approver.id,
        approver_name=approver.name,
        approver_role=approver.role,
        approver_email=approver.email,
        order_number=approver.order_number,
        approver_status=approver.status,
        link_expires_at=auth_token.link_expires_at,
    )


@router.post("/api/approve/request-code", response_model=RequestCodeResponse)
def request_verification_code(
    payload: RequestCodePayload,
    db: Session = Depends(get_db),
) -> RequestCodeResponse:
    """Generate a 6-digit code for a valid Magic Link, store its HMAC hash, and email it."""
    auth_token = _get_valid_auth_token(db, payload.token)
    max_attempts = int(os.getenv("MAX_CODE_ATTEMPTS", "5"))
    if auth_token.failed_attempts >= max_attempts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum verification attempts exceeded for this approval link.",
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

    return RequestCodeResponse(
        message="Verification code sent.",
        code_expires_at=code_expires_at,
    )


@router.post("/api/approve/confirm", response_model=ConfirmApprovalResponse)
def confirm_approval(
    payload: ConfirmApprovalPayload,
    db: Session = Depends(get_db),
) -> ConfirmApprovalResponse:
    """Validate Magic Link, 6-digit code, expiry, and typed name to record approval."""
    typed_name = payload.typed_name.strip()
    if not typed_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A non-empty typed_name is required to confirm approval.",
        )

    auth_token = _get_valid_auth_token(db, payload.token)
    now = utc_now()
    max_attempts = int(os.getenv("MAX_CODE_ATTEMPTS", "5"))

    if auth_token.code_hash is None or auth_token.code_expires_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No verification code has been requested for this link.",
        )
    if auth_token.failed_attempts >= max_attempts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum verification attempts exceeded.",
        )
    if auth_token.code_expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification code has expired.",
        )

    if not auth_service.verify_code(payload.code, auth_token.code_hash):
        auth_token.failed_attempts += 1
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid verification code.",
        )

    approver = auth_token.approver
    workflow = approver.workflow

    auth_token.consumed_at = now
    approver.status = "approved"
    approver.typed_name = typed_name
    approver.confirmed_at = now

    if all(item.status == "approved" for item in workflow.approvers):
        workflow.status = "completed"
        workflow.completed_at = now

    db.commit()

    return ConfirmApprovalResponse(
        workflow_id=workflow.id,
        workflow_reference=workflow.reference,
        workflow_status=workflow.status,
        completed_at=workflow.completed_at,
        approver_id=approver.id,
        approver_status=approver.status,
        typed_name=approver.typed_name,
        confirmed_at=approver.confirmed_at,
    )
