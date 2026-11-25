"""Business logic for coordinator workflow creation, retrieval, and activation."""
from dataclasses import dataclass
from datetime import timedelta
import os
from pathlib import Path
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Approver, AuthToken, Workflow, utc_now
from app.services import auth_service, email_service


class WorkflowNotFoundError(Exception):
    """Raised when a workflow ID does not exist."""


class WorkflowValidationError(Exception):
    """Raised when workflow input data or uploaded file is invalid."""


class WorkflowStateError(Exception):
    """Raised when a workflow transition is not permitted from its current status."""


@dataclass(frozen=True)
class ApproverSpec:
    """Validated input specification for a single workflow approver."""

    order_number: int
    name: str
    role: str
    email: str


def _resolve_upload_dir(upload_dir: Path | None = None) -> Path:
    """Return the local directory where uploaded PDFs are stored."""
    if upload_dir is not None:
        return upload_dir
    return Path(os.getenv("UPLOAD_DIR", "storage/uploads"))


def _validate_pdf_upload(original_filename: str, pdf_bytes: bytes) -> str:
    """Validate an uploaded PDF filename and header bytes, returning a safe basename."""
    safe_name = Path(original_filename or "").name.strip()
    if not safe_name or not safe_name.lower().endswith(".pdf"):
        raise WorkflowValidationError("Uploaded document must be a .pdf file.")
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF-"):
        raise WorkflowValidationError("Uploaded file is not a valid PDF document.")
    return safe_name


def _validate_approvers(approvers_data: list[ApproverSpec]) -> list[ApproverSpec]:
    """Validate approver list completeness, ordering bounds, and unique emails."""
    if not approvers_data:
        raise WorkflowValidationError("At least one approver is required.")

    validated: list[ApproverSpec] = []
    seen_emails: set[str] = set()

    for item in approvers_data:
        name = item.name.strip()
        role = item.role.strip()
        email = item.email.strip().lower()

        if item.order_number < 1:
            raise WorkflowValidationError("Approver order_number must be at least 1.")
        if not name or len(name) > 120:
            raise WorkflowValidationError("Approver name must be between 1 and 120 characters.")
        if not role or len(role) > 120:
            raise WorkflowValidationError("Approver role must be between 1 and 120 characters.")
        if (
            not email
            or len(email) > 254
            or "@" not in email
            or "." not in email.split("@", 1)[1]
            or " " in email
        ):
            raise WorkflowValidationError(f"Invalid approver email: {item.email!r}.")
        if email in seen_emails:
            raise WorkflowValidationError(
                f"Duplicate approver email in workflow: {email}."
            )

        seen_emails.add(email)
        validated.append(
            ApproverSpec(
                order_number=item.order_number,
                name=name,
                role=role,
                email=email,
            )
        )

    return validated


def create_workflow(
    db: Session,
    original_filename: str,
    pdf_bytes: bytes,
    approvers_data: list[ApproverSpec],
    upload_dir: Path | None = None,
) -> Workflow:
    """Create a draft workflow, save its PDF locally, and persist waiting approvers."""
    safe_filename = _validate_pdf_upload(original_filename, pdf_bytes)
    validated_approvers = _validate_approvers(approvers_data)

    target_dir = _resolve_upload_dir(upload_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    saved_path = target_dir / f"{uuid.uuid4().hex}.pdf"
    saved_path.write_bytes(pdf_bytes)

    try:
        # Temporary unique placeholder so we can flush, obtain the primary key,
        # and assign a collision-free sequential WF-XXXX reference atomically.
        workflow = Workflow(
            reference=f"TMP-{uuid.uuid4().hex[:12]}",
            original_filename=safe_filename,
            pdf_path=str(saved_path),
            status="draft",
        )
        db.add(workflow)
        db.flush()

        workflow.reference = f"WF-{workflow.id:04d}"

        for spec in validated_approvers:
            db.add(
                Approver(
                    workflow_id=workflow.id,
                    order_number=spec.order_number,
                    name=spec.name,
                    role=spec.role,
                    email=spec.email,
                    status="waiting",
                )
            )

        db.commit()
    except Exception:
        db.rollback()
        saved_path.unlink(missing_ok=True)
        raise

    return get_workflow(db, workflow.id)


def list_workflows(db: Session) -> list[Workflow]:
    """Return all workflows (newest first) with their ordered approvers."""
    stmt = (
        select(Workflow)
        .options(selectinload(Workflow.approvers))
        .order_by(Workflow.id.desc())
    )
    return list(db.scalars(stmt).all())


def get_workflow(db: Session, workflow_id: int) -> Workflow:
    """Return a single workflow with ordered approvers or raise WorkflowNotFoundError."""
    stmt = (
        select(Workflow)
        .options(selectinload(Workflow.approvers))
        .where(Workflow.id == workflow_id)
    )
    workflow = db.scalars(stmt).first()
    if workflow is None:
        raise WorkflowNotFoundError(f"Workflow {workflow_id} not found.")
    return workflow


def _prepare_magic_link(
    db: Session,
    workflow: Workflow,
    approver: Approver,
) -> tuple[AuthToken, tuple[str, str, str]]:
    """Revoke prior active tokens for an approver, stage a new hashed AuthToken, and build email."""
    now = utc_now()
    active_tokens = db.scalars(
        select(AuthToken).where(
            AuthToken.approver_id == approver.id,
            AuthToken.consumed_at.is_(None),
            AuthToken.revoked_at.is_(None),
        )
    ).all()
    for prior_token in active_tokens:
        prior_token.revoked_at = now

    link_expiry_minutes = int(os.getenv("LINK_EXPIRY_MINUTES", "1440"))
    base_url = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
    expires_at = now + timedelta(minutes=link_expiry_minutes)

    raw_token, token_hash = auth_service.generate_magic_token()
    auth_token = AuthToken(
        approver_id=approver.id,
        link_token_hash=token_hash,
        link_expires_at=expires_at,
    )
    db.add(auth_token)

    magic_link = f"{base_url}/approve?token={raw_token}"
    subject = f"Approval Requested: {workflow.reference} ({workflow.original_filename})"
    body = (
        f"Hello {approver.name},\n\n"
        f"You have been requested to review and approve document "
        f"'{workflow.original_filename}' (Reference: {workflow.reference}) "
        f"as {approver.role}.\n\n"
        f"Open your secure review link below:\n"
        f"{magic_link}\n\n"
        f"This link expires in {link_expiry_minutes} minutes. "
        f"Opening the link will not record your approval until you "
        f"verify a 6-digit code and explicitly confirm."
    )
    return auth_token, (approver.email, subject, body)


def prepare_stage_magic_links(
    db: Session,
    workflow: Workflow,
    approvers: list[Approver],
) -> list[tuple[str, str, str]]:
    """Transition stage approvers to pending, stage hashed tokens, and return emails to send."""
    outgoing_emails: list[tuple[str, str, str]] = []
    for approver in sorted(approvers, key=lambda item: item.id):
        approver.status = "pending"
        _, email_payload = _prepare_magic_link(db, workflow, approver)
        outgoing_emails.append(email_payload)
    return outgoing_emails


def issue_magic_link(
    db: Session,
    workflow: Workflow,
    approver: Approver,
) -> AuthToken:
    """Revoke prior active Magic Links for a pending approver and dispatch a fresh replacement."""
    if workflow.status != "active":
        raise WorkflowStateError(
            f"Cannot issue Magic Link for workflow {workflow.reference} in status '{workflow.status}'."
        )
    if approver.workflow_id != workflow.id or approver.status != "pending":
        raise WorkflowStateError(
            "Magic Links can only be issued for a pending approver in this workflow."
        )

    try:
        auth_token, (to_email, subject, body) = _prepare_magic_link(db, workflow, approver)
        db.flush()
        email_service.send_email(to_email=to_email, subject=subject, body=body)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return auth_token


def activate_workflow(db: Session, workflow_id: int) -> Workflow:
    """Activate a draft workflow, set stage-1 approvers to pending, and send Magic Links."""
    workflow = get_workflow(db, workflow_id)

    if workflow.status != "draft":
        raise WorkflowStateError(
            f"Workflow {workflow.reference} cannot be activated from status '{workflow.status}'."
        )
    if not workflow.approvers:
        raise WorkflowValidationError("Workflow must have at least one approver to activate.")

    min_order = min(approver.order_number for approver in workflow.approvers)
    stage_one_approvers = [
        approver for approver in workflow.approvers if approver.order_number == min_order
    ]

    try:
        workflow.status = "active"
        outgoing_emails = prepare_stage_magic_links(db, workflow, stage_one_approvers)
        db.flush()

        for to_email, subject, body in outgoing_emails:
            email_service.send_email(to_email=to_email, subject=subject, body=body)

        db.commit()
    except Exception:
        db.rollback()
        raise

    return get_workflow(db, workflow.id)
