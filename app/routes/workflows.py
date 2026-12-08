"""Coordinator API routes for creating, listing, inspecting, activating, and serving workflows."""
from datetime import datetime
import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Workflow
from app.services import approval_service, workflow_service
from app.services.workflow_service import (
    ApproverSpec,
    WorkflowNotFoundError,
    WorkflowStateError,
    WorkflowValidationError,
)

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


class ApproverCreate(BaseModel):
    """Input schema for one dynamic approver row."""

    order_number: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)


class ApproverResponse(BaseModel):
    """Serialized approver state returned by coordinator endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_number: int
    name: str
    role: str
    email: str
    status: str
    typed_name: str | None
    confirmed_at: datetime | None


class WorkflowResponse(BaseModel):
    """Serialized workflow metadata, summary counts, and ordered approvers."""

    id: int
    reference: str
    original_filename: str
    status: str
    created_at: datetime
    completed_at: datetime | None
    approver_count: int
    approved_count: int
    approvers: list[ApproverResponse]


def _serialize_workflow(workflow: Workflow) -> WorkflowResponse:
    ordered_approvers = sorted(workflow.approvers, key=lambda a: (a.order_number, a.id))
    return WorkflowResponse(
        id=workflow.id,
        reference=workflow.reference,
        original_filename=workflow.original_filename,
        status=workflow.status,
        created_at=workflow.created_at,
        completed_at=workflow.completed_at,
        approver_count=len(ordered_approvers),
        approved_count=sum(1 for a in ordered_approvers if a.status == "approved"),
        approvers=[ApproverResponse.model_validate(a) for a in ordered_approvers],
    )


def _parse_approvers_form(approvers_json: str) -> list[ApproverSpec]:
    try:
        raw_items = json.loads(approvers_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Field 'approvers' must be valid JSON.",
        ) from exc

    if not isinstance(raw_items, list) or len(raw_items) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="At least one approver is required.",
        )

    specs: list[ApproverSpec] = []
    for item in raw_items:
        try:
            parsed = ApproverCreate.model_validate(item)
        except ValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=exc.errors(),
            ) from exc

        specs.append(
            ApproverSpec(
                order_number=parsed.order_number,
                name=parsed.name,
                role=parsed.role,
                email=parsed.email,
            )
        )

    return specs


@router.post("", response_model=WorkflowResponse, status_code=status.HTTP_201_CREATED)
async def create_workflow_endpoint(
    file: UploadFile = File(...),
    approvers: str = Form(...),
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Create a draft workflow from an uploaded PDF and JSON-encoded approver list."""
    approver_specs = _parse_approvers_form(approvers)
    pdf_bytes = await file.read()

    try:
        workflow = workflow_service.create_workflow(
            db=db,
            original_filename=file.filename or "",
            pdf_bytes=pdf_bytes,
            approvers_data=approver_specs,
        )
    except WorkflowValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return _serialize_workflow(workflow)


@router.get("", response_model=list[WorkflowResponse])
def list_workflows_endpoint(db: Session = Depends(get_db)) -> list[WorkflowResponse]:
    """Return all workflows with summary counts and ordered approvers."""
    workflows = workflow_service.list_workflows(db)
    return [_serialize_workflow(wf) for wf in workflows]


@router.get("/{workflow_id}", response_model=WorkflowResponse)
def get_workflow_endpoint(
    workflow_id: int,
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Return full metadata and ordered approvers for a single workflow."""
    try:
        workflow = workflow_service.get_workflow(db, workflow_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return _serialize_workflow(workflow)


@router.post("/{workflow_id}/activate", response_model=WorkflowResponse)
def activate_workflow_endpoint(
    workflow_id: int,
    db: Session = Depends(get_db),
) -> WorkflowResponse:
    """Activate a draft workflow and dispatch Magic Links to stage-1 approver(s)."""
    try:
        workflow = workflow_service.activate_workflow(db, workflow_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except (WorkflowStateError, WorkflowValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return _serialize_workflow(workflow)


@router.get("/{workflow_id}/pdf", response_class=FileResponse)
def get_workflow_pdf_endpoint(
    workflow_id: int,
    db: Session = Depends(get_db),
):
    """Serve the original uploaded PDF inline for preview."""
    try:
        workflow = workflow_service.get_workflow(db, workflow_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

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


@router.get("/{workflow_id}/pdf/certified", response_class=FileResponse)
def get_certified_pdf_endpoint(
    workflow_id: int,
    db: Session = Depends(get_db),
):
    """Serve the certified PDF, building it on demand when the file is missing."""
    try:
        workflow = workflow_service.get_workflow(db, workflow_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    if workflow.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The Approval Certificate is available only once every approver has confirmed.",
        )

    try:
        finalized = approval_service.generate_certificate(workflow)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The uploaded PDF for this workflow is no longer on disk.",
        ) from exc

    return FileResponse(
        path=finalized,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{workflow.reference}_approved.pdf"'
            )
        },
    )
