"""Thin HTTP routes for approver Magic Link review, code requests, and confirmation."""
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.services import approval_service
from app.services.approval_service import (
    ApprovalLockedError,
    ApprovalNotFoundError,
    ApprovalStateError,
    ApprovalValidationError,
)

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


@router.get("/approve", response_model=ApprovalContextResponse)
def get_approval_page(
    token: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> ApprovalContextResponse:
    """Validate a Magic Link and return read-only approval context without approving."""
    try:
        auth_token = approval_service.get_approval_context(db, token)
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    except ApprovalStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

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
    try:
        code_expires_at = approval_service.request_verification_code(db, payload.token)
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    except ApprovalStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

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
    try:
        auth_token = approval_service.confirm_approval(
            db=db,
            raw_token=payload.token,
            submitted_code=payload.code,
            typed_name=payload.typed_name,
        )
    except ApprovalValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    except ApprovalStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    approver = auth_token.approver
    workflow = approver.workflow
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


@router.get("/api/approve/pdf", response_class=FileResponse)
def get_approval_pdf(
    token: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
):
    """Serve the document under review to a valid Magic Link holder, without approving it."""
    try:
        auth_token = approval_service.get_approval_context(db, token)
    except ApprovalNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalLockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    except ApprovalStateError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    workflow = auth_token.approver.workflow
    source = Path(workflow.pdf_path)
    if not source.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The uploaded PDF for this workflow is no longer on disk.",
        )

    return FileResponse(
        path=source,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{workflow.original_filename}"'
        },
    )
