"""Tests for the workflows and approvers tables."""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import Approver, Workflow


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
