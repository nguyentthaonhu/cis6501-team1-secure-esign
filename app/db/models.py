"""Database tables for approval workflows and their approvers."""
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Workflow(Base):
    """One approval transaction: a PDF plus an ordered list of approvers."""

    __tablename__ = "workflows"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'cancelled')",
            name="ck_workflow_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(20), unique=True)  # e.g. WF-0042
    original_filename: Mapped[str] = mapped_column(String(255))
    pdf_path: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    approvers: Mapped[list["Approver"]] = relationship(
        back_populates="workflow",
        order_by="Approver.order_number",
        cascade="all, delete-orphan",
    )


class Approver(Base):
    """A person who must approve a workflow at a given order (stage).

    Several approvers may share the same order_number (parallel approval).
    """

    __tablename__ = "approvers"
    __table_args__ = (
        UniqueConstraint("workflow_id", "email", name="uq_approver_email_per_workflow"),
        CheckConstraint("order_number >= 1", name="ck_approver_order_positive"),
        CheckConstraint(
            "status IN ('waiting', 'pending', 'approved')",
            name="ck_approver_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[int] = mapped_column(ForeignKey("workflows.id", ondelete="CASCADE"))
    order_number: Mapped[int]
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254))
    status: Mapped[str] = mapped_column(String(20), default="waiting")
    typed_name: Mapped[str | None] = mapped_column(String(120))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    workflow: Mapped[Workflow] = relationship(back_populates="approvers")
    auth_tokens: Mapped[list["AuthToken"]] = relationship(
        back_populates="approver",
        cascade="all, delete-orphan",
    )


class AuthToken(Base):
    """Hashed single-use Magic Link token and 6-digit verification code for an approver.

    Raw tokens and verification codes are never stored in this table.
    """

    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    approver_id: Mapped[int] = mapped_column(ForeignKey("approvers.id", ondelete="CASCADE"))
    link_token_hash: Mapped[str] = mapped_column(String(64), index=True)
    code_hash: Mapped[str | None] = mapped_column(String(64))
    link_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    approver: Mapped[Approver] = relationship(back_populates="auth_tokens")
