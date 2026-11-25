"""Security edge-case tests for Magic Links, 6-digit codes, lockout, sequence, and revocation."""
from datetime import timedelta
import json
import logging
import re

import pytest
from sqlalchemy import select

from app.db.models import Approver, AuthToken, Workflow, utc_now
from app.services import auth_service, email_service, workflow_service
from app.services.workflow_service import WorkflowStateError

SAMPLE_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
MAGIC_LINK_PATTERN = re.compile(r"https?://[^\s]+/approve\?token=([A-Za-z0-9_-]+)")
SIX_DIGIT_CODE_PATTERN = re.compile(r"\b(\d{6})\b")


def _extract_token(email: dict) -> str:
    match = MAGIC_LINK_PATTERN.search(email["body"])
    assert match is not None
    return match.group(1)


def _extract_code(email: dict) -> str:
    match = SIX_DIGIT_CODE_PATTERN.search(email["body"])
    assert match is not None
    return match.group(1)


def _different_six_digit_code(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def _setup_active_workflow(client, tmp_path, monkeypatch, approvers: list[dict] | None = None):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("APP_SECRET", "security-suite-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("LINK_EXPIRY_MINUTES", "60")
    monkeypatch.setenv("CODE_EXPIRY_MINUTES", "5")
    monkeypatch.setenv("MAX_CODE_ATTEMPTS", "5")

    sent_emails: list[dict] = []
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to_email, subject, body: sent_emails.append(
            {"to": to_email, "subject": subject, "body": body}
        ),
    )

    if approvers is None:
        approvers = [
            {
                "order_number": 1,
                "name": "Alex Student",
                "role": "Applicant",
                "email": "an_applicant@g2mail.com",
            }
        ]

    create_resp = client.post(
        "/api/workflows",
        files={"file": ("security_check.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={"approvers": json.dumps(approvers)},
    )
    assert create_resp.status_code == 201
    workflow_json = create_resp.json()

    activate_resp = client.post(f"/api/workflows/{workflow_json['id']}/activate")
    assert activate_resp.status_code == 200
    assert len(sent_emails) >= 1

    return workflow_json, sent_emails


def test_expired_magic_link_rejected_across_all_endpoints(
    client, db_session, tmp_path, monkeypatch
):
    workflow, sent_emails = _setup_active_workflow(client, tmp_path, monkeypatch)
    raw_token = _extract_token(sent_emails[0])

    # Request a valid code before expiring the Magic Link.
    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
    raw_code = _extract_code(sent_emails[-1])

    token_row = db_session.scalars(select(AuthToken)).one()
    token_row.link_expires_at = utc_now() - timedelta(seconds=1)
    db_session.commit()

    assert client.get("/approve", params={"token": raw_token}).status_code == 400
    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 400
    assert (
        client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": raw_code, "typed_name": "Alex Student"},
        ).status_code
        == 400
    )

    db_session.expire_all()
    workflow_row = db_session.get(Workflow, workflow["id"])
    assert workflow_row.status == "active"
    assert workflow_row.approvers[0].status == "pending"
    assert workflow_row.approvers[0].confirmed_at is None


def test_expired_verification_code_and_missing_code_rejected(
    client, db_session, tmp_path, monkeypatch
):
    workflow, sent_emails = _setup_active_workflow(client, tmp_path, monkeypatch)
    raw_token = _extract_token(sent_emails[0])

    # Confirming before requesting any code is rejected without incrementing failed_attempts.
    no_code_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": "123456", "typed_name": "Alex Student"},
    )
    assert no_code_resp.status_code == 400

    token_row = db_session.scalars(select(AuthToken)).one()
    assert token_row.failed_attempts == 0

    # Request code, then expire it in UTC.
    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
    raw_code = _extract_code(sent_emails[-1])

    db_session.refresh(token_row)
    token_row.code_expires_at = utc_now() - timedelta(seconds=1)
    db_session.commit()

    expired_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": raw_code, "typed_name": "Alex Student"},
    )
    assert expired_resp.status_code == 400

    db_session.expire_all()
    token_row = db_session.scalars(select(AuthToken)).one()
    workflow_row = db_session.get(Workflow, workflow["id"])
    assert token_row.consumed_at is None
    assert token_row.failed_attempts == 0
    assert workflow_row.status == "active"
    assert workflow_row.approvers[0].status == "pending"


def test_consumed_magic_link_and_code_cannot_be_reused(
    client, db_session, tmp_path, monkeypatch
):
    _, sent_emails = _setup_active_workflow(client, tmp_path, monkeypatch)
    raw_token = _extract_token(sent_emails[0])

    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
    raw_code = _extract_code(sent_emails[-1])

    confirm_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": raw_code, "typed_name": "Alex Student"},
    )
    assert confirm_resp.status_code == 200

    # Replay must fail across all approval endpoints.
    assert client.get("/approve", params={"token": raw_token}).status_code == 400
    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 400
    assert (
        client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": raw_code, "typed_name": "Alex Student"},
        ).status_code
        == 400
    )


def test_wrong_code_persists_failed_attempts_and_fifth_valid_attempt_succeeds(
    client, db_session, tmp_path, monkeypatch
):
    _, sent_emails = _setup_active_workflow(client, tmp_path, monkeypatch)
    raw_token = _extract_token(sent_emails[0])

    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
    valid_code = _extract_code(sent_emails[-1])
    wrong_code = _different_six_digit_code(valid_code)

    for expected_attempts in range(1, 5):
        resp = client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": wrong_code, "typed_name": "Alex Student"},
        )
        assert resp.status_code == 400

        db_session.expire_all()
        token_row = db_session.scalars(select(AuthToken)).one()
        assert token_row.failed_attempts == expected_attempts
        assert token_row.consumed_at is None

    # 5th attempt with the correct code still succeeds because failed_attempts == 4 < 5.
    ok_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": valid_code, "typed_name": "Alex Student"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["workflow_status"] == "completed"


def test_five_failed_attempts_permanently_lock_out_token(
    client, db_session, tmp_path, monkeypatch
):
    workflow, sent_emails = _setup_active_workflow(client, tmp_path, monkeypatch)
    raw_token = _extract_token(sent_emails[0])

    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
    valid_code = _extract_code(sent_emails[-1])
    wrong_code = _different_six_digit_code(valid_code)

    for expected_attempts in range(1, 6):
        resp = client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": wrong_code, "typed_name": "Alex Student"},
        )
        assert resp.status_code == 400

        db_session.expire_all()
        token_row = db_session.scalars(select(AuthToken)).one()
        assert token_row.failed_attempts == expected_attempts

    # 6th attempt even with the VALID code must fail permanently with HTTP 429.
    locked_confirm = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": valid_code, "typed_name": "Alex Student"},
    )
    assert locked_confirm.status_code == 429

    # Requesting a replacement code and opening /approve are also permanently locked (HTTP 429).
    locked_request_code = client.post("/api/approve/request-code", json={"token": raw_token})
    assert locked_request_code.status_code == 429

    locked_review = client.get("/approve", params={"token": raw_token})
    assert locked_review.status_code == 429

    db_session.expire_all()
    token_row = db_session.scalars(select(AuthToken)).one()
    workflow_row = db_session.get(Workflow, workflow["id"])
    assert token_row.failed_attempts == 5
    assert token_row.consumed_at is None
    assert workflow_row.status == "active"
    assert workflow_row.approvers[0].status == "pending"


def test_wrong_sequence_and_inactive_workflow_rejected(
    client, db_session, tmp_path, monkeypatch
):
    approvers = [
        {
            "order_number": 1,
            "name": "Alex Student",
            "role": "Applicant",
            "email": "an_applicant@g2mail.com",
        },
        {
            "order_number": 2,
            "name": "Prof Park Kim",
            "role": "HDR coordinator",
            "email": "p.kim@uni2sq.edu.au",
        },
    ]
    workflow, sent_emails = _setup_active_workflow(
        client, tmp_path, monkeypatch, approvers=approvers
    )
    stage1_token = _extract_token(sent_emails[0])

    workflow_row = db_session.get(Workflow, workflow["id"])
    waiting_approver = next(a for a in workflow_row.approvers if a.order_number == 2)
    assert waiting_approver.status == "waiting"

    # Service helper must refuse to issue a Magic Link to a waiting approver.
    with pytest.raises(WorkflowStateError):
        workflow_service.issue_magic_link(db_session, workflow_row, waiting_approver)

    # Even if a token row existed prematurely for a waiting approver, all routes reject it.
    premature_raw_token, premature_hash = auth_service.generate_magic_token()
    raw_code, code_hash = auth_service.generate_verification_code()
    db_session.add(
        AuthToken(
            approver_id=waiting_approver.id,
            link_token_hash=premature_hash,
            code_hash=code_hash,
            link_expires_at=utc_now() + timedelta(hours=1),
            code_expires_at=utc_now() + timedelta(minutes=5),
        )
    )
    db_session.commit()

    assert client.get("/approve", params={"token": premature_raw_token}).status_code == 400
    assert (
        client.post("/api/approve/request-code", json={"token": premature_raw_token}).status_code
        == 400
    )
    assert (
        client.post(
            "/api/approve/confirm",
            json={
                "token": premature_raw_token,
                "code": raw_code,
                "typed_name": "Prof Park Kim",
            },
        ).status_code
        == 400
    )

    # Cancelled workflow rejects an otherwise valid stage-1 token across all endpoints.
    workflow_row.status = "cancelled"
    db_session.commit()

    assert client.get("/approve", params={"token": stage1_token}).status_code == 400
    assert client.post("/api/approve/request-code", json={"token": stage1_token}).status_code == 400
    assert (
        client.post(
            "/api/approve/confirm",
            json={"token": stage1_token, "code": "000000", "typed_name": "Alex Student"},
        ).status_code
        == 400
    )


def test_cross_approver_code_mismatch_rejected_in_parallel_stage(
    client, db_session, tmp_path, monkeypatch
):
    approvers = [
        {
            "order_number": 1,
            "name": "Dr Michael Chan",
            "role": "Principal supervisor",
            "email": "m.chan@uni2sq.edu.au",
        },
        {
            "order_number": 1,
            "name": "Dr David Farmer",
            "role": "Associate supervisor",
            "email": "d.farmer@uni2sq.edu.au",
        },
    ]
    workflow, sent_emails = _setup_active_workflow(
        client, tmp_path, monkeypatch, approvers=approvers
    )
    tokens_by_email = {e["to"]: _extract_token(e) for e in sent_emails}
    token_a = tokens_by_email["m.chan@uni2sq.edu.au"]
    token_b = tokens_by_email["d.farmer@uni2sq.edu.au"]

    assert client.post("/api/approve/request-code", json={"token": token_a}).status_code == 200
    code_a = _extract_code(sent_emails[-1])
    assert client.post("/api/approve/request-code", json={"token": token_b}).status_code == 200
    code_b = _extract_code(sent_emails[-1])
    # Ensure codes differ in the negligible 1-in-1,000,000 collision case.
    while code_a == code_b:
        assert client.post("/api/approve/request-code", json={"token": token_b}).status_code == 200
        code_b = _extract_code(sent_emails[-1])

    # Submitting Approver A's valid code against Approver B's Magic Link must fail.
    cross_resp = client.post(
        "/api/approve/confirm",
        json={"token": token_b, "code": code_a, "typed_name": "Dr David Farmer"},
    )
    assert cross_resp.status_code == 400

    db_session.expire_all()
    workflow_row = db_session.get(Workflow, workflow["id"])
    assert all(a.status == "pending" for a in workflow_row.approvers)


def test_replacement_magic_link_revokes_old_token_and_new_link_works(
    client, db_session, tmp_path, monkeypatch
):
    workflow, sent_emails = _setup_active_workflow(client, tmp_path, monkeypatch)
    old_token = _extract_token(sent_emails[0])

    # Simulate partial failed attempts on the original token before reissuing.
    assert client.post("/api/approve/request-code", json={"token": old_token}).status_code == 200
    old_code = _extract_code(sent_emails[-1])
    assert (
        client.post(
            "/api/approve/confirm",
            json={
                "token": old_token,
                "code": _different_six_digit_code(old_code),
                "typed_name": "Alex Student",
            },
        ).status_code
        == 400
    )

    workflow_row = db_session.get(Workflow, workflow["id"])
    approver = workflow_row.approvers[0]

    # Issue replacement Magic Link via service helper.
    new_token_row = workflow_service.issue_magic_link(db_session, workflow_row, approver)
    new_token = _extract_token(sent_emails[-1])
    assert new_token != old_token

    db_session.expire_all()
    tokens = db_session.scalars(
        select(AuthToken).where(AuthToken.approver_id == approver.id).order_by(AuthToken.id)
    ).all()
    assert len(tokens) == 2
    assert tokens[0].revoked_at is not None
    assert tokens[0].revoked_at.tzinfo is not None
    assert tokens[1].id == new_token_row.id
    assert tokens[1].revoked_at is None
    assert tokens[1].failed_attempts == 0

    # Old Magic Link is permanently revoked across all endpoints.
    assert client.get("/approve", params={"token": old_token}).status_code == 400
    assert client.post("/api/approve/request-code", json={"token": old_token}).status_code == 400
    assert (
        client.post(
            "/api/approve/confirm",
            json={"token": old_token, "code": old_code, "typed_name": "Alex Student"},
        ).status_code
        == 400
    )

    # New Magic Link works cleanly end-to-end.
    assert client.get("/approve", params={"token": new_token}).status_code == 200
    assert client.post("/api/approve/request-code", json={"token": new_token}).status_code == 200
    new_code = _extract_code(sent_emails[-1])
    confirm_resp = client.post(
        "/api/approve/confirm",
        json={"token": new_token, "code": new_code, "typed_name": "Alex Student"},
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["workflow_status"] == "completed"


def test_replacement_verification_code_invalidates_old_code_and_preserves_attempts(
    client, db_session, tmp_path, monkeypatch, caplog
):
    with caplog.at_level(logging.DEBUG):
        _, sent_emails = _setup_active_workflow(client, tmp_path, monkeypatch)
        raw_token = _extract_token(sent_emails[0])

        assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
        first_code = _extract_code(sent_emails[-1])

        # Accumulate 2 failed attempts before requesting a replacement code.
        wrong_code = _different_six_digit_code(first_code)
        for _ in range(2):
            assert (
                client.post(
                    "/api/approve/confirm",
                    json={"token": raw_token, "code": wrong_code, "typed_name": "Alex Student"},
                ).status_code
                == 400
            )

        # Request a replacement 6-digit code; ensure it differs from first_code.
        assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
        second_code = _extract_code(sent_emails[-1])
        while second_code == first_code:
            assert (
                client.post("/api/approve/request-code", json={"token": raw_token}).status_code
                == 200
            )
            second_code = _extract_code(sent_emails[-1])

        # Prior code is immediately invalid AND failed_attempts is cumulative (2 -> 3).
        old_code_resp = client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": first_code, "typed_name": "Alex Student"},
        )
        assert old_code_resp.status_code == 400

        db_session.expire_all()
        token_row = db_session.scalars(select(AuthToken)).one()
        assert token_row.failed_attempts == 3

        # Latest replacement code succeeds.
        confirm_resp = client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": second_code, "typed_name": "Alex Student"},
        )
        assert confirm_resp.status_code == 200
        assert confirm_resp.json()["workflow_status"] == "completed"

        # Verify zero raw tokens or codes persisted in DB or logged in application logs.
        db_session.expire_all()
        token_row = db_session.scalars(select(AuthToken)).one()
        stored_text = f"{token_row.link_token_hash} {token_row.code_hash or ''}"
        app_logs = "\n".join(
            record.getMessage()
            for record in caplog.records
            if not record.name.startswith(("httpx", "httpcore"))
        )
        for secret in (raw_token, first_code, second_code):
            assert secret not in stored_text
            assert secret not in app_logs
