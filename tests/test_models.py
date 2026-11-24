"""Tests for the workflows, approvers, and auth_tokens tables."""
from datetime import timedelta

import pytest
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.db.models import Approver, AuthToken, Workflow, utc_now


def make_workflow(reference="WF-0001"):
    return Workflow(
        reference=reference,
        original_filename="confirmation_of_candidature.pdf",
        pdf_path="sample_data/confirmation_of_candidature.pdf",
    )


def test_new_workflow_starts_as_draft(db_session):
    workflow = make_workflow()
    db_session.add(workflow)
    db_session.flush()

    assert workflow.id is not None
    assert workflow.status == "draft"
    assert workflow.created_at is not None
    assert workflow.completed_at is None


def test_approvers_are_returned_in_order_including_parallel(db_session):
    workflow = make_workflow()
    # Added out of order on purpose; Order 2 has two parallel approvers.
    workflow.approvers = [
        Approver(order_number=3, name="Prof Park Kim", role="HDR Coordinator",
                 email="p.kim@uni2sq.edu.au"),
        Approver(order_number=1, name="Alex Student", role="HDR Candidate",
                 email="an_applicant@g2mail.com"),
        Approver(order_number=2, name="Dr Michael Chan", role="Principal Supervisor",
                 email="m.chan@uni2sq.edu.au"),
        Approver(order_number=2, name="Dr David Farmer", role="Associate Supervisor",
                 email="d.farmer@uni2sq.edu.au"),
    ]
    db_session.add(workflow)
    db_session.flush()
    db_session.expire_all()  # force a fresh read from the database

    saved = db_session.scalars(select(Workflow).where(Workflow.reference == "WF-0001")).one()
    orders = [approver.order_number for approver in saved.approvers]
    assert orders == [1, 2, 2, 3]
    assert all(approver.status == "waiting" for approver in saved.approvers)


def test_same_email_cannot_be_added_twice_to_one_workflow(db_session):
    workflow = make_workflow()
    workflow.approvers = [
        Approver(order_number=1, name="Dr Michael Chan", role="Principal Supervisor",
                 email="m.chan@uni2sq.edu.au"),
        Approver(order_number=2, name="Dr Michael Chan", role="Principal Supervisor",
                 email="m.chan@uni2sq.edu.au"),
    ]
    db_session.add(workflow)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_order_number_must_be_at_least_one(db_session):
    workflow = make_workflow()
    workflow.approvers = [
        Approver(order_number=0, name="Alex Student", role="HDR Candidate",
                 email="an_applicant@g2mail.com"),
    ]
    db_session.add(workflow)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_unknown_status_is_rejected(db_session):
    workflow = make_workflow()
    workflow.status = "signed"
    db_session.add(workflow)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_deleting_a_workflow_deletes_its_approvers(db_session):
    workflow = make_workflow()
    workflow.approvers = [
        Approver(order_number=1, name="Alex Student", role="HDR Candidate",
                 email="an_applicant@g2mail.com"),
    ]
    db_session.add(workflow)
    db_session.flush()

    db_session.delete(workflow)
    db_session.flush()

    assert db_session.scalars(select(Approver)).all() == []


def test_auth_token_creation_defaults_and_nullable_fields(db_session):
    workflow = make_workflow()
    approver = Approver(
        order_number=1,
        name="Alex Student",
        role="Applicant",
        email="an_applicant@g2mail.com",
    )
    workflow.approvers = [approver]
    expires_at = utc_now() + timedelta(hours=24)
    token = AuthToken(
        approver=approver,
        link_token_hash="a" * 64,
        link_expires_at=expires_at,
    )
    db_session.add(workflow)
    db_session.flush()
    db_session.expire_all()

    saved_token = db_session.scalars(select(AuthToken)).one()
    assert saved_token.id is not None
    assert saved_token.approver_id == approver.id
    assert saved_token.link_token_hash == "a" * 64
    assert saved_token.link_expires_at == expires_at
    assert saved_token.failed_attempts == 0
    assert saved_token.created_at is not None
    assert saved_token.created_at.tzinfo is not None
    assert saved_token.code_hash is None
    assert saved_token.code_expires_at is None
    assert saved_token.revoked_at is None
    assert saved_token.consumed_at is None


def test_auth_token_bidirectional_relationship_with_approver(db_session):
    workflow = make_workflow()
    approver = Approver(
        order_number=1,
        name="Dr Michael Chan",
        role="Principal Supervisor",
        email="m.chan@uni2sq.edu.au",
    )
    workflow.approvers = [approver]
    now = utc_now()
    first_token = AuthToken(
        link_token_hash="1" * 64,
        link_expires_at=now + timedelta(hours=24),
        revoked_at=now,
    )
    second_token = AuthToken(
        link_token_hash="2" * 64,
        code_hash="3" * 64,
        link_expires_at=now + timedelta(hours=24),
        code_expires_at=now + timedelta(minutes=5),
    )
    approver.auth_tokens = [first_token, second_token]
    db_session.add(workflow)
    db_session.flush()
    db_session.expire_all()

    saved_approver = db_session.scalars(select(Approver)).one()
    assert len(saved_approver.auth_tokens) == 2
    assert {t.link_token_hash for t in saved_approver.auth_tokens} == {"1" * 64, "2" * 64}
    assert all(t.approver.id == saved_approver.id for t in saved_approver.auth_tokens)


def test_deleting_an_approver_deletes_its_auth_tokens(db_session):
    workflow = make_workflow()
    approver = Approver(
        order_number=1,
        name="Alex Student",
        role="Applicant",
        email="an_applicant@g2mail.com",
    )
    approver.auth_tokens = [
        AuthToken(
            link_token_hash="b" * 64,
            link_expires_at=utc_now() + timedelta(hours=24),
        )
    ]
    workflow.approvers = [approver]
    db_session.add(workflow)
    db_session.flush()

    db_session.delete(approver)
    db_session.flush()

    assert db_session.scalars(select(AuthToken)).all() == []


def test_deleting_a_workflow_deletes_its_auth_tokens(db_session):
    workflow = make_workflow()
    approver = Approver(
        order_number=1,
        name="Alex Student",
        role="Applicant",
        email="an_applicant@g2mail.com",
    )
    approver.auth_tokens = [
        AuthToken(
            link_token_hash="c" * 64,
            link_expires_at=utc_now() + timedelta(hours=24),
        )
    ]
    workflow.approvers = [approver]
    db_session.add(workflow)
    db_session.flush()

    db_session.delete(workflow)
    db_session.flush()

    assert db_session.scalars(select(Approver)).all() == []
    assert db_session.scalars(select(AuthToken)).all() == []


def test_auth_tokens_link_token_hash_is_indexed(db_session):
    indexes = inspect(db_session.get_bind()).get_indexes("auth_tokens")
    indexed_columns = [tuple(idx["column_names"]) for idx in indexes]
    assert ("link_token_hash",) in indexed_columns
