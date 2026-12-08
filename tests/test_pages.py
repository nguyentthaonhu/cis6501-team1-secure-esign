"""Work Package 6: browser pages (Jinja2) for the coordinator and the approver."""
import json
import re

from sqlalchemy import select

from app.db.models import Approver, AuthToken, utc_now
from app.services import email_service

SAMPLE_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
MAGIC_LINK_PATTERN = re.compile(r"https?://[^\s]+/approve\?token=([A-Za-z0-9_-]+)")
BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}


def _create_workflow(client, tmp_path, monkeypatch, filename="hdr_form.pdf"):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    resp = client.post(
        "/api/workflows",
        files={"file": (filename, SAMPLE_PDF_BYTES, "application/pdf")},
        data={
            "approvers": json.dumps(
                [
                    {"order_number": 1, "name": "Alex Student", "role": "Applicant",
                     "email": "an_applicant@g2mail.com"},
                    {"order_number": 2, "name": "Dr Michael Chan", "role": "Principal supervisor",
                     "email": "m.chan@uni2sq.edu.au"},
                    {"order_number": 2, "name": "Dr David Farmer", "role": "Associate supervisor",
                     "email": "d.farmer@uni2sq.edu.au"},
                ]
            )
        },
    )
    assert resp.status_code == 201
    return resp.json()


def _activate_and_get_token(client, monkeypatch, workflow_id):
    monkeypatch.setenv("APP_SECRET", "pages-test-secret")
    monkeypatch.setenv("BASE_URL", "http://localhost:8000")
    sent: list[dict] = []
    monkeypatch.setattr(
        email_service,
        "send_email",
        lambda to_email, subject, body: sent.append({"to": to_email, "body": body}),
    )
    assert client.post(f"/api/workflows/{workflow_id}/activate").status_code == 200
    match = MAGIC_LINK_PATTERN.search(sent[0]["body"])
    assert match is not None
    return match.group(1)


# ---------------------------------------------------------------- coordinator pages

def test_dashboard_page_renders_html_shell(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    body = resp.text
    assert 'id="workflow-list"' in body
    assert 'id="create-form"' in body
    assert "/static/js/dashboard.js" in body
    assert "No handwritten-signature image is collected or stored" in body


def test_static_assets_are_served(client):
    css = client.get("/static/css/app.css")
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    for path in ("common.js", "dashboard.js", "workflow_status.js", "approve.js"):
        assert client.get(f"/static/js/{path}").status_code == 200
    assert client.get("/static/img/icons.svg").status_code == 200


def test_workflow_status_page_renders_for_existing_workflow(client, tmp_path, monkeypatch):
    workflow = _create_workflow(client, tmp_path, monkeypatch, filename="HDR_<i>draft.pdf")

    resp = client.get(f"/workflows/{workflow['id']}")
    assert resp.status_code == 200
    body = resp.text
    assert workflow["reference"] in body
    assert f'data-workflow-id="{workflow["id"]}"' in body
    assert "/static/js/workflow_status.js" in body
    # Filenames typed by users are escaped, never rendered as HTML.
    assert "HDR_<i>draft.pdf" not in body
    assert "HDR_&lt;i&gt;draft.pdf" in body


def test_workflow_status_page_returns_404_page_for_unknown_workflow(client):
    resp = client.get("/workflows/999999")
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("text/html")
    assert "Workflow not found" in resp.text


# ---------------------------------------------------------------- approver page

def test_approve_page_renders_html_for_browsers_without_token_or_approval(
    client, db_session, tmp_path, monkeypatch
):
    workflow = _create_workflow(client, tmp_path, monkeypatch)
    raw_token = _activate_and_get_token(client, monkeypatch, workflow["id"])

    resp = client.get("/approve", params={"token": raw_token}, headers=BROWSER)
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    assert resp.headers["referrer-policy"] == "no-referrer"
    assert "no-store" in resp.headers["cache-control"]

    body = resp.text
    assert workflow["reference"] in body
    assert "Alex Student" in body
    assert "an_applicant@g2mail.com" in body
    assert "Email me a code" in body
    assert "Confirm approval" in body
    assert "/static/js/approve.js" in body
    # The raw Magic Link token must never be written into the HTML.
    assert raw_token not in body

    # Opening the page in a browser never records an approval.
    approver = db_session.scalars(
        select(Approver).where(
            Approver.workflow_id == workflow["id"], Approver.order_number == 1
        )
    ).one()
    assert approver.status == "pending"
    assert approver.confirmed_at is None


def test_approve_json_contract_unchanged_for_api_clients(client, tmp_path, monkeypatch):
    workflow = _create_workflow(client, tmp_path, monkeypatch)
    raw_token = _activate_and_get_token(client, monkeypatch, workflow["id"])

    resp = client.get(
        "/approve", params={"token": raw_token}, headers={"Accept": "application/json"}
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    data = resp.json()
    assert data["workflow_reference"] == workflow["reference"]
    assert data["approver_name"] == "Alex Student"
    assert raw_token not in json.dumps(data)


def test_approve_page_shows_friendly_error_states(client, db_session, tmp_path, monkeypatch):
    # Unknown link -> 404 page
    resp = client.get("/approve", params={"token": "not-a-real-token"}, headers=BROWSER)
    assert resp.status_code == 404
    assert resp.headers["content-type"].startswith("text/html")
    assert "This link is not recognised" in resp.text

    workflow = _create_workflow(client, tmp_path, monkeypatch)
    raw_token = _activate_and_get_token(client, monkeypatch, workflow["id"])
    auth_token = db_session.scalars(select(AuthToken)).one()

    # Locked link (5 failed attempts) -> 429 page
    auth_token.failed_attempts = 5
    db_session.commit()
    resp = client.get("/approve", params={"token": raw_token}, headers=BROWSER)
    assert resp.status_code == 429
    assert "This link is locked" in resp.text
    assert raw_token not in resp.text

    # Expired link -> 400 page
    auth_token.failed_attempts = 0
    auth_token.link_expires_at = utc_now()
    db_session.commit()
    resp = client.get("/approve", params={"token": raw_token}, headers=BROWSER)
    assert resp.status_code == 400
    assert "This link has expired" in resp.text
    assert raw_token not in resp.text
