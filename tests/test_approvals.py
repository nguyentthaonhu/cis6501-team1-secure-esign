"""End-to-end vertical slice tests for the single-approver Magic Link confirmation flow."""
from datetime import timedelta
import hashlib
import hmac
import json
import logging
import re

from sqlalchemy import select

from app.db.models import Approver, AuthToken, Workflow, utc_now
from app.services import email_service

SAMPLE_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
MAGIC_LINK_PATTERN = re.compile(r"https?://[^\s]+/approve\?token=([A-Za-z0-9_-]+)")
SIX_DIGIT_CODE_PATTERN = re.compile(r"\b(\d{6})\b")


def _setup_single_approver_active_workflow(client, tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("APP_SECRET", "vertical-slice-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("LINK_EXPIRY_MINUTES", "60")
    monkeypatch.setenv("CODE_EXPIRY_MINUTES", "5")

    sent_emails: list[dict] = []

    def fake_send_email(to_email: str, subject: str, body: str) -> None:
        sent_emails.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setattr(email_service, "send_email", fake_send_email)

    create_resp = client.post(
        "/api/workflows",
        files={"file": ("ethics_form.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "approvers": json.dumps(
                [
                    {
                        "order_number": 1,
                        "name": "Alex Chen",
                        "role": "Finance Officer",
                        "email": "alex.chen@uni2sq.edu.au",
                    }
                ]
            )
        },
    )
    assert create_resp.status_code == 201
    workflow = create_resp.json()

    activate_resp = client.post(f"/api/workflows/{workflow['id']}/activate")
    assert activate_resp.status_code == 200
    assert len(sent_emails) == 1

    match = MAGIC_LINK_PATTERN.search(sent_emails[0]["body"])
    assert match is not None
    raw_token = match.group(1)

    return workflow, raw_token, sent_emails


def test_single_approver_vertical_slice_end_to_end(
    client, db_session, tmp_path, monkeypatch, caplog
):
    with caplog.at_level(logging.DEBUG):
        workflow, raw_token, sent_emails = _setup_single_approver_active_workflow(
            client, tmp_path, monkeypatch
        )

        # 1. Opening /approve validates the link and returns context without approving.
        review_resp = client.get("/approve", params={"token": raw_token})
        assert review_resp.status_code == 200
        review_body = review_resp.json()
        assert review_body["workflow_id"] == workflow["id"]
        assert review_body["workflow_reference"] == workflow["reference"]
        assert review_body["original_filename"] == "ethics_form.pdf"
        assert review_body["approver_name"] == "Alex Chen"
        assert review_body["approver_status"] == "pending"
        assert raw_token not in json.dumps(review_body)

        approver_row = db_session.scalars(
            select(Approver).where(Approver.workflow_id == workflow["id"])
        ).one()
        assert approver_row.status == "pending"
        assert approver_row.confirmed_at is None

        # 2. Requesting a 6-digit code stores only its HMAC hash and never approves.
        before_code = utc_now()
        code_resp = client.post("/api/approve/request-code", json={"token": raw_token})
        after_code = utc_now()
        assert code_resp.status_code == 200
        assert len(sent_emails) == 2
        assert sent_emails[1]["to"] == "alex.chen@uni2sq.edu.au"

        code_match = SIX_DIGIT_CODE_PATTERN.search(sent_emails[1]["body"])
        assert code_match is not None
        raw_code = code_match.group(1)
        assert raw_code not in json.dumps(code_resp.json())

        db_session.refresh(approver_row)
        assert approver_row.status == "pending"
        assert approver_row.confirmed_at is None

        token_row = db_session.scalars(
            select(AuthToken).where(AuthToken.approver_id == approver_row.id)
        ).one()
        expected_token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        expected_code_hash = hmac.new(
            b"vertical-slice-test-secret",
            raw_code.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        assert token_row.link_token_hash == expected_token_hash
        assert token_row.link_token_hash != raw_token
        assert token_row.code_hash == expected_code_hash
        assert token_row.code_hash != raw_code
        assert token_row.consumed_at is None
        assert token_row.code_expires_at is not None
        assert token_row.code_expires_at.tzinfo is not None
        assert (
            before_code + timedelta(minutes=4)
            <= token_row.code_expires_at
            <= after_code + timedelta(minutes=6)
        )

        # 3. Explicit confirmation with valid code + typed_name completes the workflow.
        confirm_resp = client.post(
            "/api/approve/confirm",
            json={
                "token": raw_token,
                "code": raw_code,
                "typed_name": "Alex Chen",
            },
        )
        assert confirm_resp.status_code == 200
        confirm_body = confirm_resp.json()
        assert confirm_body["approver_status"] == "approved"
        assert confirm_body["typed_name"] == "Alex Chen"
        assert confirm_body["confirmed_at"] is not None
        assert confirm_body["workflow_status"] == "completed"
        assert confirm_body["completed_at"] is not None
        assert raw_token not in json.dumps(confirm_body)
        assert raw_code not in json.dumps(confirm_body)

        db_session.refresh(token_row)
        db_session.refresh(approver_row)
        workflow_row = db_session.get(Workflow, workflow["id"])

        assert token_row.consumed_at is not None
        assert approver_row.status == "approved"
        assert approver_row.typed_name == "Alex Chen"
        assert approver_row.confirmed_at is not None
        assert workflow_row.status == "completed"
        assert workflow_row.completed_at is not None

        # 4. Consumed token cannot be reused.
        assert client.get("/approve", params={"token": raw_token}).status_code == 400
        assert (
            client.post(
                "/api/approve/confirm",
                json={"token": raw_token, "code": raw_code, "typed_name": "Alex Chen"},
            ).status_code
            == 400
        )

        # 5. Raw token and 6-digit code must never appear in application logs
        #    (exclude TestClient's httpx/httpcore transport echo of request URLs).
        app_logs = "\n".join(
            record.getMessage()
            for record in caplog.records
            if not record.name.startswith(("httpx", "httpcore"))
        )
        assert raw_token not in app_logs
        assert raw_code not in app_logs


def test_get_approve_rejects_invalid_revoked_and_expired_tokens(
    client, db_session, tmp_path, monkeypatch
):
    workflow, raw_token, _ = _setup_single_approver_active_workflow(
        client, tmp_path, monkeypatch
    )

    assert client.get("/approve", params={"token": "nonexistent-token"}).status_code == 404

    token_row = db_session.scalars(select(AuthToken)).one()

    # Revoked token
    token_row.revoked_at = utc_now()
    db_session.commit()
    assert client.get("/approve", params={"token": raw_token}).status_code == 400

    # Expired token (unrevoke first)
    token_row.revoked_at = None
    token_row.link_expires_at = utc_now() - timedelta(minutes=1)
    db_session.commit()
    assert client.get("/approve", params={"token": raw_token}).status_code == 400

    # Approver remains pending and workflow remains active
    workflow_row = db_session.get(Workflow, workflow["id"])
    assert workflow_row.status == "active"
    assert workflow_row.approvers[0].status == "pending"


def test_confirm_rejects_wrong_code_expired_code_and_blank_typed_name(
    client, db_session, tmp_path, monkeypatch
):
    workflow, raw_token, sent_emails = _setup_single_approver_active_workflow(
        client, tmp_path, monkeypatch
    )

    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
    raw_code = SIX_DIGIT_CODE_PATTERN.search(sent_emails[1]["body"]).group(1)
    wrong_code = f"{(int(raw_code) + 1) % 1_000_000:06d}"

    # Blank / whitespace typed_name rejected
    blank_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": raw_code, "typed_name": "   "},
    )
    assert blank_resp.status_code == 422

    # Wrong code rejected and failed_attempts incremented
    wrong_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": wrong_code, "typed_name": "Alex Chen"},
    )
    assert wrong_resp.status_code == 400

    token_row = db_session.scalars(select(AuthToken)).one()
    assert token_row.failed_attempts == 1
    assert token_row.consumed_at is None

    # Expired code rejected
    token_row.code_expires_at = utc_now() - timedelta(seconds=1)
    db_session.commit()

    expired_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": raw_code, "typed_name": "Alex Chen"},
    )
    assert expired_resp.status_code == 400

    workflow_row = db_session.get(Workflow, workflow["id"])
    assert workflow_row.status == "active"
    assert workflow_row.completed_at is None
    assert workflow_row.approvers[0].status == "pending"
