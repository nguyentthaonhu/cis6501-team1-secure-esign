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


def _extract_magic_token(email: dict) -> str:
    match = MAGIC_LINK_PATTERN.search(email["body"])
    assert match is not None
    return match.group(1)


def _extract_six_digit_code(email: dict) -> str:
    match = SIX_DIGIT_CODE_PATTERN.search(email["body"])
    assert match is not None
    return match.group(1)


def _complete_approver_step(
    client,
    sent_emails: list[dict],
    raw_token: str,
    expected_email: str,
    typed_name: str,
) -> tuple[dict, str]:
    """Run GET /approve, request-code, and confirm for one pending approver."""
    review_resp = client.get("/approve", params={"token": raw_token})
    assert review_resp.status_code == 200
    assert raw_token not in json.dumps(review_resp.json())

    email_count_before_code = len(sent_emails)
    code_resp = client.post("/api/approve/request-code", json={"token": raw_token})
    assert code_resp.status_code == 200
    assert len(sent_emails) == email_count_before_code + 1
    assert sent_emails[-1]["to"] == expected_email

    raw_code = _extract_six_digit_code(sent_emails[-1])
    assert raw_code not in json.dumps(code_resp.json())

    confirm_resp = client.post(
        "/api/approve/confirm",
        json={"token": raw_token, "code": raw_code, "typed_name": typed_name},
    )
    assert confirm_resp.status_code == 200
    confirm_body = confirm_resp.json()
    assert raw_token not in json.dumps(confirm_body)
    assert raw_code not in json.dumps(confirm_body)
    return confirm_body, raw_code


def test_six_persona_sequential_and_parallel_demo_end_to_end(
    client, db_session, tmp_path, monkeypatch, caplog
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("APP_SECRET", "demo-progression-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("LINK_EXPIRY_MINUTES", "60")
    monkeypatch.setenv("CODE_EXPIRY_MINUTES", "5")

    sent_emails: list[dict] = []

    def fake_send_email(to_email: str, subject: str, body: str) -> None:
        sent_emails.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setattr(email_service, "send_email", fake_send_email)

    personas = [
        {
            "order_number": 1,
            "name": "Alex Student",
            "role": "Applicant",
            "email": "an_applicant@g2mail.com",
        },
        {
            "order_number": 2,
            "name": "Dr Michael Chan",
            "role": "Principal supervisor",
            "email": "m.chan@uni2sq.edu.au",
        },
        {
            "order_number": 2,
            "name": "Dr David Farmer",
            "role": "Associate supervisor",
            "email": "d.farmer@uni2sq.edu.au",
        },
        {
            "order_number": 3,
            "name": "Prof Park Kim",
            "role": "HDR coordinator",
            "email": "p.kim@uni2sq.edu.au",
        },
        {
            "order_number": 4,
            "name": "Dr Rowan Goodwin",
            "role": "Head of Macro Area",
            "email": "r.goodwin@uni2sq.edu.au",
        },
        {
            "order_number": 5,
            "name": "Prof Arthur Hadley",
            "role": "Associate Head (Research)",
            "email": "a.hadley@uni2sq.edu.au",
        },
    ]

    all_raw_secrets: list[str] = []

    def _approvers_by_email(workflow_id: int) -> dict[str, Approver]:
        rows = db_session.scalars(
            select(Approver).where(Approver.workflow_id == workflow_id)
        ).all()
        return {row.email: row for row in rows}

    def _token_count_for(approver_id: int) -> int:
        return len(
            db_session.scalars(
                select(AuthToken).where(AuthToken.approver_id == approver_id)
            ).all()
        )

    with caplog.at_level(logging.DEBUG):
        create_resp = client.post(
            "/api/workflows",
            files={"file": ("hdr_application.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
            data={"approvers": json.dumps(personas)},
        )
        assert create_resp.status_code == 201
        workflow_id = create_resp.json()["id"]

        # Activate: only Order 1 (Alex Student) becomes pending and gets a Magic Link.
        activate_resp = client.post(f"/api/workflows/{workflow_id}/activate")
        assert activate_resp.status_code == 200
        assert [e["to"] for e in sent_emails] == ["an_applicant@g2mail.com"]

        by_email = _approvers_by_email(workflow_id)
        assert by_email["an_applicant@g2mail.com"].status == "pending"
        assert _token_count_for(by_email["an_applicant@g2mail.com"].id) == 1
        for future_email in (
            "m.chan@uni2sq.edu.au",
            "d.farmer@uni2sq.edu.au",
            "p.kim@uni2sq.edu.au",
            "r.goodwin@uni2sq.edu.au",
            "a.hadley@uni2sq.edu.au",
        ):
            assert by_email[future_email].status == "waiting"
            assert _token_count_for(by_email[future_email].id) == 0

        # Order 1 confirms -> unlocks both parallel Order 2 supervisors.
        token_order_1 = _extract_magic_token(sent_emails[0])
        all_raw_secrets.append(token_order_1)
        body_1, code_1 = _complete_approver_step(
            client, sent_emails, token_order_1, "an_applicant@g2mail.com", "Alex Student"
        )
        all_raw_secrets.append(code_1)
        assert body_1["workflow_status"] == "active"
        assert body_1["completed_at"] is None

        stage_2_emails = sent_emails[-2:]
        assert {e["to"] for e in stage_2_emails} == {
            "m.chan@uni2sq.edu.au",
            "d.farmer@uni2sq.edu.au",
        }
        stage_2_tokens = {e["to"]: _extract_magic_token(e) for e in stage_2_emails}
        all_raw_secrets.extend(stage_2_tokens.values())

        db_session.expire_all()
        by_email = _approvers_by_email(workflow_id)
        assert by_email["an_applicant@g2mail.com"].status == "approved"
        assert by_email["m.chan@uni2sq.edu.au"].status == "pending"
        assert by_email["d.farmer@uni2sq.edu.au"].status == "pending"
        for future_email in (
            "p.kim@uni2sq.edu.au",
            "r.goodwin@uni2sq.edu.au",
            "a.hadley@uni2sq.edu.au",
        ):
            assert by_email[future_email].status == "waiting"
            assert _token_count_for(by_email[future_email].id) == 0

        # Order 2A (Dr Michael Chan) confirms -> workflow stays active; Order 3 MUST NOT unlock yet.
        emails_before_2a = len(sent_emails)
        body_2a, code_2a = _complete_approver_step(
            client,
            sent_emails,
            stage_2_tokens["m.chan@uni2sq.edu.au"],
            "m.chan@uni2sq.edu.au",
            "Dr Michael Chan",
        )
        all_raw_secrets.append(code_2a)
        assert body_2a["workflow_status"] == "active"
        assert body_2a["completed_at"] is None
        # Only 1 new email was sent (Dr Michael Chan's 6-digit code); zero emails for Prof Park Kim.
        assert len(sent_emails) == emails_before_2a + 1
        assert all(e["to"] != "p.kim@uni2sq.edu.au" for e in sent_emails)

        db_session.expire_all()
        by_email = _approvers_by_email(workflow_id)
        assert by_email["m.chan@uni2sq.edu.au"].status == "approved"
        assert by_email["d.farmer@uni2sq.edu.au"].status == "pending"
        assert by_email["p.kim@uni2sq.edu.au"].status == "waiting"
        assert _token_count_for(by_email["p.kim@uni2sq.edu.au"].id) == 0

        # Order 2B (Dr David Farmer) confirms -> Order 3 (Prof Park Kim) unlocks.
        body_2b, code_2b = _complete_approver_step(
            client,
            sent_emails,
            stage_2_tokens["d.farmer@uni2sq.edu.au"],
            "d.farmer@uni2sq.edu.au",
            "Dr David Farmer",
        )
        all_raw_secrets.append(code_2b)
        assert body_2b["workflow_status"] == "active"
        assert sent_emails[-1]["to"] == "p.kim@uni2sq.edu.au"
        token_order_3 = _extract_magic_token(sent_emails[-1])
        all_raw_secrets.append(token_order_3)

        db_session.expire_all()
        by_email = _approvers_by_email(workflow_id)
        assert by_email["d.farmer@uni2sq.edu.au"].status == "approved"
        assert by_email["p.kim@uni2sq.edu.au"].status == "pending"
        assert _token_count_for(by_email["p.kim@uni2sq.edu.au"].id) == 1
        assert by_email["r.goodwin@uni2sq.edu.au"].status == "waiting"
        assert _token_count_for(by_email["r.goodwin@uni2sq.edu.au"].id) == 0
        assert by_email["a.hadley@uni2sq.edu.au"].status == "waiting"
        assert _token_count_for(by_email["a.hadley@uni2sq.edu.au"].id) == 0

        # Order 3 (Prof Park Kim) confirms -> Order 4 (Dr Rowan Goodwin) unlocks.
        body_3, code_3 = _complete_approver_step(
            client, sent_emails, token_order_3, "p.kim@uni2sq.edu.au", "Prof Park Kim"
        )
        all_raw_secrets.append(code_3)
        assert body_3["workflow_status"] == "active"
        assert sent_emails[-1]["to"] == "r.goodwin@uni2sq.edu.au"
        token_order_4 = _extract_magic_token(sent_emails[-1])
        all_raw_secrets.append(token_order_4)

        db_session.expire_all()
        by_email = _approvers_by_email(workflow_id)
        assert by_email["r.goodwin@uni2sq.edu.au"].status == "pending"
        assert by_email["a.hadley@uni2sq.edu.au"].status == "waiting"
        assert _token_count_for(by_email["a.hadley@uni2sq.edu.au"].id) == 0

        # Order 4 (Dr Rowan Goodwin) confirms -> Order 5 (Prof Arthur Hadley) unlocks.
        body_4, code_4 = _complete_approver_step(
            client,
            sent_emails,
            token_order_4,
            "r.goodwin@uni2sq.edu.au",
            "Dr Rowan Goodwin",
        )
        all_raw_secrets.append(code_4)
        assert body_4["workflow_status"] == "active"
        assert sent_emails[-1]["to"] == "a.hadley@uni2sq.edu.au"
        token_order_5 = _extract_magic_token(sent_emails[-1])
        all_raw_secrets.append(token_order_5)

        # Order 5 (Prof Arthur Hadley) confirms -> workflow completes!
        emails_before_5 = len(sent_emails)
        body_5, code_5 = _complete_approver_step(
            client,
            sent_emails,
            token_order_5,
            "a.hadley@uni2sq.edu.au",
            "Prof Arthur Hadley",
        )
        all_raw_secrets.append(code_5)
        assert body_5["workflow_status"] == "completed"
        assert body_5["completed_at"] is not None
        # Only Prof Arthur Hadley's 6-digit code email was sent (no extra Magic Link).
        assert len(sent_emails) == emails_before_5 + 1

        db_session.expire_all()
        workflow_row = db_session.get(Workflow, workflow_id)
        assert workflow_row.status == "completed"
        assert workflow_row.completed_at is not None
        assert workflow_row.completed_at.tzinfo is not None
        assert len(workflow_row.approvers) == 6
        assert all(a.status == "approved" for a in workflow_row.approvers)
        assert all(a.typed_name and a.confirmed_at is not None for a in workflow_row.approvers)

        # Verify zero raw tokens or codes persisted in DB or logged in app logs.
        tokens = db_session.scalars(select(AuthToken)).all()
        assert len(tokens) == 6
        stored_hashes = " ".join(
            f"{t.link_token_hash} {t.code_hash or ''}" for t in tokens
        )
        app_logs = "\n".join(
            record.getMessage()
            for record in caplog.records
            if not record.name.startswith(("httpx", "httpcore"))
        )
        for secret in all_raw_secrets:
            assert secret not in stored_hashes
            assert secret not in app_logs


def test_non_contiguous_order_numbers_progress_sequentially(
    client, db_session, tmp_path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("APP_SECRET", "non-contiguous-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")

    sent_emails: list[dict] = []
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to_email, subject, body: sent_emails.append(
            {"to": to_email, "subject": subject, "body": body}
        ),
    )

    create_resp = client.post(
        "/api/workflows",
        files={"file": ("gap_orders.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "approvers": json.dumps(
                [
                    {
                        "order_number": 1,
                        "name": "First Approver",
                        "role": "Initiator",
                        "email": "first@uni2sq.edu.au",
                    },
                    {
                        "order_number": 3,
                        "name": "Third Approver",
                        "role": "Finaliser",
                        "email": "third@uni2sq.edu.au",
                    },
                ]
            )
        },
    )
    assert create_resp.status_code == 201
    workflow_id = create_resp.json()["id"]

    assert client.post(f"/api/workflows/{workflow_id}/activate").status_code == 200
    assert [e["to"] for e in sent_emails] == ["first@uni2sq.edu.au"]

    token_1 = _extract_magic_token(sent_emails[0])
    body_1, _ = _complete_approver_step(
        client, sent_emails, token_1, "first@uni2sq.edu.au", "First Approver"
    )
    assert body_1["workflow_status"] == "active"
    assert sent_emails[-1]["to"] == "third@uni2sq.edu.au"

    token_3 = _extract_magic_token(sent_emails[-1])
    body_3, _ = _complete_approver_step(
        client, sent_emails, token_3, "third@uni2sq.edu.au", "Third Approver"
    )
    assert body_3["workflow_status"] == "completed"


def test_stage_advancement_rolls_back_if_next_stage_email_fails(
    client, db_session, tmp_path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("APP_SECRET", "rollback-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")

    sent_emails: list[dict] = []
    fail_on_recipient: set[str] = set()

    def flaky_send_email(to_email: str, subject: str, body: str) -> None:
        if to_email in fail_on_recipient:
            raise RuntimeError("Simulated SMTP failure")
        sent_emails.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setattr(email_service, "send_email", flaky_send_email)

    create_resp = client.post(
        "/api/workflows",
        files={"file": ("rollback_test.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "approvers": json.dumps(
                [
                    {
                        "order_number": 1,
                        "name": "Stage One",
                        "role": "Applicant",
                        "email": "stage1@uni2sq.edu.au",
                    },
                    {
                        "order_number": 2,
                        "name": "Stage Two",
                        "role": "Reviewer",
                        "email": "stage2@uni2sq.edu.au",
                    },
                ]
            )
        },
    )
    assert create_resp.status_code == 201
    workflow_id = create_resp.json()["id"]

    assert client.post(f"/api/workflows/{workflow_id}/activate").status_code == 200
    token_1 = _extract_magic_token(sent_emails[0])

    assert client.post("/api/approve/request-code", json={"token": token_1}).status_code == 200
    code_1 = _extract_six_digit_code(sent_emails[-1])

    # Fail when Stage 2 Magic Link email is dispatched during Stage 1 confirmation.
    fail_on_recipient.add("stage2@uni2sq.edu.au")
    try:
        client.post(
            "/api/approve/confirm",
            json={"token": token_1, "code": code_1, "typed_name": "Stage One"},
        )
        assert False, "Expected SMTP failure to propagate"
    except RuntimeError:
        pass

    db_session.expire_all()
    approvers = {
        a.email: a
        for a in db_session.scalars(
            select(Approver).where(Approver.workflow_id == workflow_id)
        ).all()
    }
    assert approvers["stage1@uni2sq.edu.au"].status == "pending"
    assert approvers["stage1@uni2sq.edu.au"].confirmed_at is None
    assert approvers["stage2@uni2sq.edu.au"].status == "waiting"

    stage1_token = db_session.scalars(
        select(AuthToken).where(AuthToken.approver_id == approvers["stage1@uni2sq.edu.au"].id)
    ).one()
    assert stage1_token.consumed_at is None

    stage2_tokens = db_session.scalars(
        select(AuthToken).where(AuthToken.approver_id == approvers["stage2@uni2sq.edu.au"].id)
    ).all()
    assert stage2_tokens == []
