"""Tests for the Approval Certificate service and the PDF preview/download routes."""
from io import BytesIO
import json
import re

import pymupdf
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import select

from app.db.models import Approver
from app.services import email_service, pdf_service

MAGIC_LINK_PATTERN = re.compile(r"https?://[^\s]+/approve\?token=([A-Za-z0-9_-]+)")
SIX_DIGIT_CODE_PATTERN = re.compile(r"\b(\d{6})\b")

PERSONAS = [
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


def _real_pdf_bytes(pages: int = 3) -> bytes:
    """Build a small but genuine PDF so PyMuPDF can open and append to it."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for number in range(1, pages + 1):
        pdf.drawString(72, 760, f"HDR Confirmation of Candidature - original page {number}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _sample_workflow_data() -> dict:
    """Plain certificate input, deliberately free of any ORM object."""
    from datetime import datetime, timezone

    return {
        "reference": "WF-0042",
        "original_filename": "hdr_confirmation_form.pdf",
        "status": "completed",
        "completed_at": datetime(2026, 12, 8, 6, 30, tzinfo=timezone.utc),
        "approvals": [
            {
                "order_number": index + 1,
                "name": persona["name"],
                "role": persona["role"],
                "email": persona["email"],
                "typed_name": persona["name"],
                "confirmed_at": datetime(2026, 12, 8, index + 1, 5, tzinfo=timezone.utc),
                "status": "approved",
                "approver_id": 10 + index,
                "auth_token_id": 20 + index,
            }
            for index, persona in enumerate(PERSONAS)
        ],
    }


def _setup_completed_workflow(client, db_session, tmp_path, monkeypatch):
    """Run the full 6-persona scenario and return the workflow id and the raw secrets used."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("FINALIZED_DIR", str(tmp_path / "finalized"))
    monkeypatch.setenv("APP_SECRET", "certificate-suite-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("LINK_EXPIRY_MINUTES", "60")
    monkeypatch.setenv("CODE_EXPIRY_MINUTES", "5")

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
        files={"file": ("hdr_confirmation_form.pdf", _real_pdf_bytes(), "application/pdf")},
        data={"approvers": json.dumps(PERSONAS)},
    )
    assert create_resp.status_code == 201
    workflow_id = create_resp.json()["id"]

    assert client.post(f"/api/workflows/{workflow_id}/activate").status_code == 200

    raw_secrets: list[str] = []
    seen_emails = 0

    while True:
        new_links = []
        for message in sent_emails[seen_emails:]:
            match = MAGIC_LINK_PATTERN.search(message["body"])
            if match:
                new_links.append(match.group(1))
        seen_emails = len(sent_emails)
        if not new_links:
            break

        for raw_token in new_links:
            raw_secrets.append(raw_token)
            before = len(sent_emails)
            assert (
                client.post("/api/approve/request-code", json={"token": raw_token}).status_code
                == 200
            )
            raw_code = SIX_DIGIT_CODE_PATTERN.search(sent_emails[before]["body"]).group(1)
            raw_secrets.append(raw_code)
            seen_emails = len(sent_emails)

            approver = db_session.scalars(
                select(Approver).where(Approver.workflow_id == workflow_id)
            ).all()
            typed_name = next(
                person["name"]
                for person in PERSONAS
                if person["email"] == sent_emails[before]["to"]
            )
            assert approver  # the workflow still has its approvers
            confirm_resp = client.post(
                "/api/approve/confirm",
                json={"token": raw_token, "code": raw_code, "typed_name": typed_name},
            )
            assert confirm_resp.status_code == 200

    return workflow_id, raw_secrets


def test_append_certificate_adds_one_page_and_leaves_the_original_untouched(tmp_path):
    """The original pages and the original file on disk must both survive unchanged."""
    source = tmp_path / "original.pdf"
    source.write_bytes(_real_pdf_bytes(pages=3))
    original_bytes = source.read_bytes()
    destination = tmp_path / "finalized" / "WF-0042_approved.pdf"

    returned = pdf_service.append_approval_certificate(
        input_pdf_path=str(source),
        output_pdf_path=str(destination),
        workflow_data=_sample_workflow_data(),
    )

    assert returned == str(destination)
    assert destination.is_file()
    assert source.read_bytes() == original_bytes

    original = pymupdf.open(str(source))
    finalized = pymupdf.open(str(destination))
    try:
        assert finalized.page_count == original.page_count + 1
        for index in range(original.page_count):
            assert original[index].get_text() == finalized[index].get_text()
    finally:
        original.close()
        finalized.close()


def test_certificate_page_contains_every_required_field_group(tmp_path):
    """Spec 03: all six field groups must be present on the certificate page."""
    source = tmp_path / "original.pdf"
    source.write_bytes(_real_pdf_bytes(pages=1))
    destination = tmp_path / "WF-0042_approved.pdf"
    data = _sample_workflow_data()

    pdf_service.append_approval_certificate(str(source), str(destination), data)

    document = pymupdf.open(str(destination))
    try:
        assert document.page_count == 2  # the certificate stays on a single page
        certificate = document[-1].get_text()
    finally:
        document.close()

    # 1. Document details
    assert data["reference"] in certificate
    assert data["original_filename"] in certificate
    assert data["status"] in certificate
    # 2. Approver details and 3. Confirmation details
    for approval in data["approvals"]:
        assert f"Order {approval['order_number']} - " in certificate
        assert approval["name"] in certificate
        assert approval["role"] in certificate
        assert approval["email"] in certificate
        assert f"Typed name: {approval['typed_name']}" in certificate
        # 5. Audit details
        assert f"approver ID {approval['approver_id']}" in certificate
        assert f"confirmation event ID {approval['auth_token_id']}" in certificate
    assert certificate.count("UTC") >= len(data["approvals"])
    # 4. Approval method and 6. Privacy statement
    assert "Typed-name confirmation using a single-use Magic Link" in certificate
    assert pdf_service.PRIVACY_STATEMENT in certificate


def test_certificate_holds_no_raw_tokens_or_codes(
    client, db_session, tmp_path, monkeypatch
):
    """Spec 04 case 8: no Magic Link token and no 6-digit code may reach the final PDF."""
    workflow_id, raw_secrets = _setup_completed_workflow(
        client, db_session, tmp_path, monkeypatch
    )
    assert len(raw_secrets) == len(PERSONAS) * 2

    response = client.get(f"/api/workflows/{workflow_id}/pdf/certified")
    assert response.status_code == 200

    finalized = tmp_path / "finalized" / "WF-0001_approved.pdf"
    candidates = list((tmp_path / "finalized").glob("*_approved.pdf"))
    assert candidates, "the certified PDF should have been written to FINALIZED_DIR"

    document = pymupdf.open(str(candidates[0]))
    try:
        whole = "".join(page.get_text() for page in document)
    finally:
        document.close()

    for secret in raw_secrets:
        assert secret not in whole
    assert "/approve?token=" not in whole
    assert pdf_service.PRIVACY_STATEMENT in whole


def test_original_pdf_route_serves_the_upload(client, db_session, tmp_path, monkeypatch):
    """The coordinator preview route returns the uploaded PDF inline."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))

    create_resp = client.post(
        "/api/workflows",
        files={"file": ("hdr_confirmation_form.pdf", _real_pdf_bytes(), "application/pdf")},
        data={"approvers": json.dumps(PERSONAS[:1])},
    )
    assert create_resp.status_code == 201
    workflow_id = create_resp.json()["id"]

    response = client.get(f"/api/workflows/{workflow_id}/pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "inline" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")

    assert client.get("/api/workflows/999999/pdf").status_code == 404


def test_certified_pdf_route_is_409_until_the_workflow_completes(
    client, db_session, tmp_path, monkeypatch
):
    """The download must be refused while the workflow is still collecting approvals."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("FINALIZED_DIR", str(tmp_path / "finalized"))

    create_resp = client.post(
        "/api/workflows",
        files={"file": ("hdr_confirmation_form.pdf", _real_pdf_bytes(), "application/pdf")},
        data={"approvers": json.dumps(PERSONAS)},
    )
    assert create_resp.status_code == 201
    workflow_id = create_resp.json()["id"]

    assert client.get(f"/api/workflows/{workflow_id}/pdf/certified").status_code == 409
    assert client.get("/api/workflows/999999/pdf/certified").status_code == 404


def test_certified_pdf_route_downloads_after_completion(
    client, db_session, tmp_path, monkeypatch
):
    """Once every approver has confirmed, the certified PDF downloads as an attachment."""
    workflow_id, _ = _setup_completed_workflow(client, db_session, tmp_path, monkeypatch)

    response = client.get(f"/api/workflows/{workflow_id}/pdf/certified")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert "_approved.pdf" in response.headers["content-disposition"]

    document = pymupdf.open(stream=response.content, filetype="pdf")
    try:
        assert document.page_count == 4  # three original pages plus the certificate
        assert pdf_service.PRIVACY_STATEMENT in document[-1].get_text()
    finally:
        document.close()


def test_approver_pdf_route_serves_document_then_rejects_a_consumed_link(
    client, db_session, tmp_path, monkeypatch
):
    """An approver can preview the document, and the link stops working once it is used."""
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("FINALIZED_DIR", str(tmp_path / "finalized"))
    monkeypatch.setenv("APP_SECRET", "approver-preview-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("LINK_EXPIRY_MINUTES", "60")
    monkeypatch.setenv("CODE_EXPIRY_MINUTES", "5")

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
        files={"file": ("hdr_confirmation_form.pdf", _real_pdf_bytes(), "application/pdf")},
        data={"approvers": json.dumps(PERSONAS[:1])},
    )
    workflow_id = create_resp.json()["id"]
    assert client.post(f"/api/workflows/{workflow_id}/activate").status_code == 200

    raw_token = MAGIC_LINK_PATTERN.search(sent_emails[0]["body"]).group(1)

    response = client.get("/api/approve/pdf", params={"token": raw_token})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")

    assert client.get("/api/approve/pdf", params={"token": "not-a-real-token"}).status_code == 404

    before = len(sent_emails)
    assert client.post("/api/approve/request-code", json={"token": raw_token}).status_code == 200
    raw_code = SIX_DIGIT_CODE_PATTERN.search(sent_emails[before]["body"]).group(1)
    assert (
        client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": raw_code, "typed_name": "Alex Student"},
        ).status_code
        == 200
    )

    assert client.get("/api/approve/pdf", params={"token": raw_token}).status_code == 400
