"""API tests for Coordinator Workflow creation, listing, retrieval, and activation."""
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import re

from sqlalchemy import select

from app.db.models import AuthToken, Workflow, utc_now
from app.services import email_service

SAMPLE_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
MAGIC_LINK_PATTERN = re.compile(r"https?://[^\s]+/approve\?token=([A-Za-z0-9_-]+)")


def _create_sample_workflow(
    client,
    approvers: list[dict],
    filename: str = "travel_request.pdf",
    content: bytes = SAMPLE_PDF_BYTES,
    content_type: str = "application/pdf",
):
    return client.post(
        "/api/workflows",
        files={"file": (filename, content, content_type)},
        data={"approvers": json.dumps(approvers)},
    )


def test_create_draft_workflow_with_dynamic_ordered_approvers(
    client, db_session, tmp_path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    # Submit approvers intentionally out of order, including parallel stage-1 approvers.
    approvers = [
        {
            "order_number": 2,
            "name": "Dr. Priya Nair",
            "role": "Dean of Engineering",
            "email": "priya.nair@uni2sq.edu.au",
        },
        {
            "order_number": 1,
            "name": "Alex Chen",
            "role": "Finance Officer",
            "email": "Alex.Chen@uni2sq.edu.au",
        },
        {
            "order_number": 1,
            "name": "Sam Patel",
            "role": "Operations Lead",
            "email": "sam.patel@uni2sq.edu.au",
        },
    ]

    response = _create_sample_workflow(client, approvers)
    assert response.status_code == 201

    body = response.json()
    assert re.fullmatch(r"WF-\d{4,}", body["reference"])
    assert body["original_filename"] == "travel_request.pdf"
    assert body["status"] == "draft"
    assert body["completed_at"] is None
    assert body["approver_count"] == 3
    assert body["approved_count"] == 0
    assert [a["order_number"] for a in body["approvers"]] == [1, 1, 2]
    assert [a["status"] for a in body["approvers"]] == ["waiting", "waiting", "waiting"]
    assert body["approvers"][0]["email"] == "alex.chen@uni2sq.edu.au"

    # Confirm the PDF was stored locally inside UPLOAD_DIR with matching bytes.
    workflow_row = db_session.get(Workflow, body["id"])
    assert workflow_row is not None
    saved_file = Path(workflow_row.pdf_path)
    assert saved_file.parent == tmp_path
    assert saved_file.exists()
    assert saved_file.read_bytes() == SAMPLE_PDF_BYTES


def test_create_workflow_rejects_non_pdf_files(client, db_session, tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    approvers = [
        {
            "order_number": 1,
            "name": "Alex Chen",
            "role": "Finance Officer",
            "email": "alex.chen@uni2sq.edu.au",
        }
    ]

    # Wrong extension
    resp_txt = _create_sample_workflow(
        client,
        approvers,
        filename="notes.txt",
        content=b"plain text",
        content_type="text/plain",
    )
    assert resp_txt.status_code in (400, 422)

    # Spoofed .pdf extension without PDF magic header
    resp_fake_pdf = _create_sample_workflow(
        client,
        approvers,
        filename="spoofed.pdf",
        content=b"not actually a pdf",
        content_type="application/pdf",
    )
    assert resp_fake_pdf.status_code in (400, 422)

    # Empty PDF file
    resp_empty = _create_sample_workflow(
        client,
        approvers,
        filename="empty.pdf",
        content=b"",
        content_type="application/pdf",
    )
    assert resp_empty.status_code in (400, 422)

    assert list(tmp_path.iterdir()) == []
    assert db_session.scalars(select(Workflow)).all() == []


def test_create_workflow_rejects_zero_or_invalid_approvers(
    client, db_session, tmp_path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    # Zero approvers
    resp_empty = _create_sample_workflow(client, [])
    assert resp_empty.status_code in (400, 422)

    # Malformed JSON
    resp_bad_json = client.post(
        "/api/workflows",
        files={"file": ("doc.pdf", SAMPLE_PDF_BYTES, "application/pdf")},
        data={"approvers": "not-json"},
    )
    assert resp_bad_json.status_code in (400, 422)

    # order_number < 1
    resp_bad_order = _create_sample_workflow(
        client,
        [
            {
                "order_number": 0,
                "name": "Alex Chen",
                "role": "Finance Officer",
                "email": "alex.chen@uni2sq.edu.au",
            }
        ],
    )
    assert resp_bad_order.status_code in (400, 422)

    # Duplicate email (case-insensitive) in one workflow
    resp_dup = _create_sample_workflow(
        client,
        [
            {
                "order_number": 1,
                "name": "Alex Chen",
                "role": "Finance Officer",
                "email": "alex.chen@uni2sq.edu.au",
            },
            {
                "order_number": 2,
                "name": "Alex Chen Duplicate",
                "role": "Approver",
                "email": "ALEX.CHEN@uni2sq.edu.au",
            },
        ],
    )
    assert resp_dup.status_code in (400, 422)

    assert list(tmp_path.iterdir()) == []
    assert db_session.scalars(select(Workflow)).all() == []


def test_list_and_get_workflows(client, tmp_path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    assert client.get("/api/workflows").json() == []

    first = _create_sample_workflow(
        client,
        [
            {
                "order_number": 2,
                "name": "Dr. Priya Nair",
                "role": "Dean",
                "email": "priya.nair@uni2sq.edu.au",
            },
            {
                "order_number": 1,
                "name": "Alex Chen",
                "role": "Coordinator",
                "email": "alex.chen@uni2sq.edu.au",
            },
        ],
        filename="budget_v1.pdf",
    ).json()

    second = _create_sample_workflow(
        client,
        [
            {
                "order_number": 1,
                "name": "Sam Patel",
                "role": "Operations Lead",
                "email": "sam.patel@uni2sq.edu.au",
            }
        ],
        filename="budget_v2.pdf",
    ).json()

    assert first["reference"] != second["reference"]
    assert int(second["reference"].split("-")[1]) > int(first["reference"].split("-")[1])

    list_resp = client.get("/api/workflows")
    assert list_resp.status_code == 200
    listed = list_resp.json()
    assert len(listed) == 2
    assert {item["id"] for item in listed} == {first["id"], second["id"]}

    detail_resp = client.get(f"/api/workflows/{first['id']}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["reference"] == first["reference"]
    assert detail["original_filename"] == "budget_v1.pdf"
    assert [a["order_number"] for a in detail["approvers"]] == [1, 2]

    missing_resp = client.get("/api/workflows/999999")
    assert missing_resp.status_code == 404


def test_activate_workflow_creates_hashed_tokens_and_emails_stage_one(
    client, db_session, tmp_path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("LINK_EXPIRY_MINUTES", "60")

    sent_emails: list[dict] = []

    def fake_send_email(to_email: str, subject: str, body: str) -> None:
        sent_emails.append({"to": to_email, "subject": subject, "body": body})

    monkeypatch.setattr(email_service, "send_email", fake_send_email)

    created = _create_sample_workflow(
        client,
        [
            {
                "order_number": 1,
                "name": "Alex Chen",
                "role": "Finance Officer",
                "email": "alex.chen@uni2sq.edu.au",
            },
            {
                "order_number": 1,
                "name": "Sam Patel",
                "role": "Operations Lead",
                "email": "sam.patel@uni2sq.edu.au",
            },
            {
                "order_number": 2,
                "name": "Dr. Priya Nair",
                "role": "Dean of Engineering",
                "email": "priya.nair@uni2sq.edu.au",
            },
        ],
        filename="grant_approval.pdf",
    ).json()

    before_activate = utc_now()
    activate_resp = client.post(f"/api/workflows/{created['id']}/activate")
    after_activate = utc_now()

    assert activate_resp.status_code == 200
    activated = activate_resp.json()
    assert activated["status"] == "active"

    statuses_by_email = {a["email"]: a["status"] for a in activated["approvers"]}
    assert statuses_by_email == {
        "alex.chen@uni2sq.edu.au": "pending",
        "sam.patel@uni2sq.edu.au": "pending",
        "priya.nair@uni2sq.edu.au": "waiting",
    }

    # Only stage-1 approvers receive Magic Link emails.
    assert len(sent_emails) == 2
    assert {msg["to"] for msg in sent_emails} == {
        "alex.chen@uni2sq.edu.au",
        "sam.patel@uni2sq.edu.au",
    }

    db_tokens = db_session.scalars(select(AuthToken)).all()
    assert len(db_tokens) == 2
    tokens_by_approver_id = {token.approver_id: token for token in db_tokens}
    approver_ids_by_email = {a["email"]: a["id"] for a in activated["approvers"]}

    response_text = json.dumps(activated)
    for msg in sent_emails:
        assert created["reference"] in msg["subject"]
        match = MAGIC_LINK_PATTERN.search(msg["body"])
        assert match is not None
        assert msg["body"].find("http://localhost:8000/approve?token=") != -1

        raw_token = match.group(1)
        expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        approver_id = approver_ids_by_email[msg["to"]]
        token_row = tokens_by_approver_id[approver_id]

        # Raw token must never be stored in DB or exposed in the HTTP response.
        assert token_row.link_token_hash == expected_hash
        assert token_row.link_token_hash != raw_token
        assert raw_token not in response_text
        assert token_row.code_hash is None
        assert token_row.consumed_at is None
        assert token_row.revoked_at is None
        assert token_row.link_expires_at.tzinfo is not None
        assert (
            before_activate + timedelta(minutes=59)
            <= token_row.link_expires_at
            <= after_activate + timedelta(minutes=61)
        )

    # Stage-2 approver has no AuthToken row yet.
    assert approver_ids_by_email["priya.nair@uni2sq.edu.au"] not in tokens_by_approver_id


def test_activate_workflow_rejects_missing_or_already_active(
    client, tmp_path, monkeypatch
):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))

    sent_emails: list[dict] = []
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to_email, subject, body: sent_emails.append(
            {"to": to_email, "subject": subject, "body": body}
        ),
    )

    assert client.post("/api/workflows/999999/activate").status_code == 404

    created = _create_sample_workflow(
        client,
        [
            {
                "order_number": 1,
                "name": "Alex Chen",
                "role": "Finance Officer",
                "email": "alex.chen@uni2sq.edu.au",
            }
        ],
    ).json()

    first_activate = client.post(f"/api/workflows/{created['id']}/activate")
    assert first_activate.status_code == 200
    assert len(sent_emails) == 1

    second_activate = client.post(f"/api/workflows/{created['id']}/activate")
    assert second_activate.status_code == 400
    assert len(sent_emails) == 1
