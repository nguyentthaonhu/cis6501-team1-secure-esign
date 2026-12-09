"""Work Package 7: the 6-persona UAT walkthrough, driven through the browser surface.

Each test matches one numbered step of the UAT table in ``docs/TEST_EVIDENCE.md`` so the
evidence log can cite a test name instead of a screenshot. Everything runs against the
Jinja2 pages and the JSON endpoints the pages' JavaScript calls, with SMTP replaced by an
in-memory capture that stands in for Mailpit.
"""
from datetime import datetime, timezone
from io import BytesIO
import json
import re

import pymupdf
import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services import email_service

BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
MAGIC_LINK_PATTERN = re.compile(r"https?://[^\s]+/approve\?token=([A-Za-z0-9_-]+)")
SIX_DIGIT_CODE_PATTERN = re.compile(r"\b(\d{6})\b")

# docs/specs/04_ui_and_testing.md - fictional personas only, fictional mail domains only.
PERSONAS = [
    {"order_number": 1, "name": "Alex Student", "role": "Applicant",
     "email": "an_applicant@g2mail.com"},
    {"order_number": 2, "name": "Dr Michael Chan", "role": "Principal supervisor",
     "email": "m.chan@uni2sq.edu.au"},
    {"order_number": 2, "name": "Dr David Farmer", "role": "Associate supervisor",
     "email": "d.farmer@uni2sq.edu.au"},
    {"order_number": 3, "name": "Prof Park Kim", "role": "HDR coordinator",
     "email": "p.kim@uni2sq.edu.au"},
    {"order_number": 4, "name": "Dr Rowan Goodwin", "role": "Head of Macro Area",
     "email": "r.goodwin@uni2sq.edu.au"},
    {"order_number": 5, "name": "Prof Arthur Hadley", "role": "Associate Head (Research)",
     "email": "a.hadley@uni2sq.edu.au"},
]


def _hdr_pdf_bytes(pages: int = 3) -> bytes:
    """A genuine multi-page PDF standing in for the uploaded HDR candidature form."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for number in range(1, pages + 1):
        pdf.drawString(72, 760, f"HDR Confirmation of Candidature - original page {number}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


class DemoRun:
    """Drives the standard 6-persona demo and keeps every observation it makes."""

    def __init__(self, client, tmp_path, monkeypatch):
        monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
        monkeypatch.setenv("FINALIZED_DIR", str(tmp_path / "finalized"))
        monkeypatch.setenv("APP_SECRET", "uat-walkthrough-secret")
        monkeypatch.setenv("BASE_URL", "http://localhost:8000")
        monkeypatch.setenv("LINK_EXPIRY_MINUTES", "1440")
        monkeypatch.setenv("CODE_EXPIRY_MINUTES", "5")

        self.client = client
        self.tmp_path = tmp_path
        self.mailbox: list[dict] = []
        self.raw_secrets: list[str] = []
        self.workflow_id: int | None = None
        self.reference: str | None = None

        monkeypatch.setattr(
            email_service,
            "send_email",
            lambda to_email, subject, body: self.mailbox.append(
                {"to": to_email, "subject": subject, "body": body}
            ),
        )

    # ------------------------------------------------------------------ step 1 and 2
    def create_draft(self) -> dict:
        """What the dashboard's create form posts when the coordinator uploads a PDF."""
        response = self.client.post(
            "/api/workflows",
            files={
                "file": (
                    "hdr_confirmation_form.pdf",
                    _hdr_pdf_bytes(),
                    "application/pdf",
                )
            },
            data={"approvers": json.dumps(PERSONAS)},
        )
        assert response.status_code == 201, response.text
        payload = response.json()
        self.workflow_id = payload["id"]
        self.reference = payload["reference"]
        return payload

    def activate(self):
        """What the dashboard's Activate button posts."""
        return self.client.post(f"/api/workflows/{self.workflow_id}/activate")

    # ------------------------------------------------------------------ mailbox helpers
    def links_since(self, seen: int) -> list[str]:
        """Raw Magic Link tokens that arrived in the mailbox after the given position."""
        tokens = []
        for message in self.mailbox[seen:]:
            match = MAGIC_LINK_PATTERN.search(message["body"])
            if match:
                tokens.append(match.group(1))
        return tokens

    def recipient_of_token(self, raw_token: str) -> str:
        for message in self.mailbox:
            if raw_token in message["body"]:
                return message["to"]
        raise AssertionError("that Magic Link was never emailed")

    # ------------------------------------------------------------------ steps 3 and 4
    def open_approval_page(self, raw_token: str):
        """Step 3: the approver opens the Magic Link in a browser."""
        return self.client.get("/approve", params={"token": raw_token}, headers=BROWSER)

    def preview_pdf(self, raw_token: str):
        return self.client.get("/api/approve/pdf", params={"token": raw_token})

    def request_code(self, raw_token: str) -> str:
        """Step 4a: the 'Email me a code' button; returns the raw code from the mailbox."""
        before = len(self.mailbox)
        response = self.client.post("/api/approve/request-code", json={"token": raw_token})
        assert response.status_code == 200, response.text
        code = SIX_DIGIT_CODE_PATTERN.search(self.mailbox[before]["body"]).group(1)
        self.raw_secrets.append(code)
        return code

    def confirm(self, raw_token: str, code: str, typed_name: str):
        """Step 4b: the 'Confirm approval' button."""
        return self.client.post(
            "/api/approve/confirm",
            json={"token": raw_token, "code": code, "typed_name": typed_name},
        )

    def confirm_by_token(self, raw_token: str):
        """Walk one approver all the way through, returning the confirm response."""
        self.raw_secrets.append(raw_token)
        recipient = self.recipient_of_token(raw_token)
        typed_name = next(p["name"] for p in PERSONAS if p["email"] == recipient)
        code = self.request_code(raw_token)
        return self.confirm(raw_token, code, typed_name)

    # ------------------------------------------------------------------ state readers
    def detail(self) -> dict:
        response = self.client.get(f"/api/workflows/{self.workflow_id}")
        assert response.status_code == 200
        return response.json()

    def approvers_at(self, order_number: int) -> list[dict]:
        return [a for a in self.detail()["approvers"] if a["order_number"] == order_number]

    def status_page(self):
        return self.client.get(f"/workflows/{self.workflow_id}", headers=BROWSER)

    def run_until_order(self, order_number: int) -> list[str]:
        """Approve every stage before ``order_number`` and return that stage's raw tokens."""
        seen = 0
        while True:
            tokens = self.links_since(seen)
            assert tokens, "the next stage never received a Magic Link"
            seen = len(self.mailbox)
            first_recipient = self.recipient_of_token(tokens[0])
            current_order = next(
                p["order_number"] for p in PERSONAS if p["email"] == first_recipient
            )
            if current_order == order_number:
                return tokens
            for token in tokens:
                assert self.confirm_by_token(token).status_code == 200

    def run_to_completion(self) -> None:
        """Confirm every approver, stage by stage, until no further Magic Link arrives."""
        seen = 0
        while True:
            tokens = self.links_since(seen)
            if not tokens:
                return
            seen = len(self.mailbox)
            for token in tokens:
                assert self.confirm_by_token(token).status_code == 200


@pytest.fixture()
def demo(client, tmp_path, monkeypatch) -> DemoRun:
    return DemoRun(client, tmp_path, monkeypatch)


# ---------------------------------------------------------------------------- step 1

def test_uat_step_1_coordinator_uploads_pdf_and_creates_draft(demo):
    """Workflow saved in the workflows table with status draft."""
    assert demo.client.get("/", headers=BROWSER).status_code == 200

    created = demo.create_draft()

    assert created["status"] == "draft"
    assert created["reference"].startswith("WF-")
    assert created["original_filename"] == "hdr_confirmation_form.pdf"
    assert len(demo.detail()["approvers"]) == len(PERSONAS)
    assert demo.mailbox == [], "a draft must not email anybody"
    assert demo.status_page().status_code == 200


# ---------------------------------------------------------------------------- step 2

def test_uat_step_2_activation_locks_the_order_and_emails_stage_one(demo):
    """Status moves to active, order locked, stage 1 pending, stage 1 Magic Links sent."""
    demo.create_draft()

    assert demo.activate().status_code == 200

    detail = demo.detail()
    assert detail["status"] == "active"

    stage_one = demo.approvers_at(1)
    assert [a["status"] for a in stage_one] == ["pending"]
    for later_order in (2, 3, 4, 5):
        assert all(a["status"] == "waiting" for a in demo.approvers_at(later_order))

    # Order locked: the workflow cannot be activated a second time.
    assert demo.activate().status_code == 400

    assert len(demo.mailbox) == 1
    assert demo.mailbox[0]["to"] == "an_applicant@g2mail.com"
    assert MAGIC_LINK_PATTERN.search(demo.mailbox[0]["body"]) is not None


# ---------------------------------------------------------------------------- step 3

def test_uat_step_3_opening_the_magic_link_shows_the_pdf_and_records_nothing(demo):
    """PDF renders cleanly; status remains pending because opening a link approves nothing."""
    demo.create_draft()
    demo.activate()
    raw_token = demo.links_since(0)[0]

    page = demo.open_approval_page(raw_token)
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert "Alex Student" in page.text
    assert raw_token not in page.text, "the raw token must never be rendered into the HTML"

    preview = demo.preview_pdf(raw_token)
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "application/pdf"
    document = pymupdf.open(stream=preview.content, filetype="pdf")
    try:
        assert document.page_count == 3
        assert "original page 1" in document[0].get_text()
    finally:
        document.close()

    assert demo.approvers_at(1)[0]["status"] == "pending"
    assert demo.approvers_at(1)[0]["confirmed_at"] is None
    assert len(demo.mailbox) == 1, "viewing the document must not send any email"


# ---------------------------------------------------------------------------- step 4

def test_uat_step_4_code_and_typed_name_approve_and_unlock_stage_two(demo):
    """Status moves to approved with a UTC timestamp, and stage 2 is unlocked."""
    demo.create_draft()
    demo.activate()
    raw_token = demo.links_since(0)[0]

    code = demo.request_code(raw_token)
    assert len(code) == 6 and code.isdigit()
    assert demo.approvers_at(1)[0]["status"] == "pending", "asking for a code approves nothing"

    response = demo.confirm(raw_token, code, "Alex Student")
    assert response.status_code == 200

    approver = demo.approvers_at(1)[0]
    assert approver["status"] == "approved"
    assert approver["typed_name"] == "Alex Student"
    assert approver["confirmed_at"] is not None
    confirmed_at = datetime.fromisoformat(approver["confirmed_at"])
    assert confirmed_at.tzinfo is not None, "timestamps must carry an offset, never be naive"
    assert confirmed_at.astimezone(timezone.utc).year == datetime.now(timezone.utc).year

    stage_two = demo.approvers_at(2)
    assert sorted(a["status"] for a in stage_two) == ["pending", "pending"]
    assert sorted(m["to"] for m in demo.mailbox[-2:]) == [
        "d.farmer@uni2sq.edu.au",
        "m.chan@uni2sq.edu.au",
    ]


# ---------------------------------------------------------------------------- step 5

def test_uat_step_5_parallel_stage_waits_for_the_second_supervisor(demo):
    """Approver A is approved, the next stage stays waiting, and no premature email is sent."""
    demo.create_draft()
    demo.activate()
    parallel_tokens = demo.run_until_order(2)
    assert len(parallel_tokens) == 2

    mailbox_before = len(demo.mailbox)
    assert demo.confirm_by_token(parallel_tokens[0]).status_code == 200

    stage_two = {a["name"]: a["status"] for a in demo.approvers_at(2)}
    assert sorted(stage_two.values()) == ["approved", "pending"]
    assert all(a["status"] == "waiting" for a in demo.approvers_at(3))

    # One request-code email only; no stage 3 Magic Link may go out yet.
    assert len(demo.mailbox) == mailbox_before + 1
    assert demo.links_since(mailbox_before) == []


# ---------------------------------------------------------------------------- step 6

def test_uat_step_6_second_supervisor_completes_the_parallel_stage(demo):
    """The parallel stage completes and the next stage receives its Magic Link."""
    demo.create_draft()
    demo.activate()
    parallel_tokens = demo.run_until_order(2)
    assert demo.confirm_by_token(parallel_tokens[0]).status_code == 200

    mailbox_before = len(demo.mailbox)
    assert demo.confirm_by_token(parallel_tokens[1]).status_code == 200

    assert all(a["status"] == "approved" for a in demo.approvers_at(2))
    assert [a["status"] for a in demo.approvers_at(3)] == ["pending"]

    new_links = demo.links_since(mailbox_before)
    assert len(new_links) == 1
    assert demo.recipient_of_token(new_links[0]) == "p.kim@uni2sq.edu.au"


# ---------------------------------------------------------------------------- step 7

def test_uat_step_7_final_confirmation_completes_the_workflow_and_certificate(demo):
    """Workflow completes and the certified PDF carries the Approval Certificate."""
    demo.create_draft()
    demo.activate()

    demo.run_to_completion()

    detail = demo.detail()
    assert detail["status"] == "completed"
    assert detail["completed_at"] is not None
    assert all(a["status"] == "approved" for a in detail["approvers"])

    certified = demo.client.get(f"/api/workflows/{demo.workflow_id}/pdf/certified")
    assert certified.status_code == 200
    assert "attachment" in certified.headers["content-disposition"]

    document = pymupdf.open(stream=certified.content, filetype="pdf")
    try:
        assert document.page_count == 4, "three original pages plus one certificate page"
        certificate = document[-1].get_text()
        whole = "".join(page.get_text() for page in document)
    finally:
        document.close()

    for persona in PERSONAS:
        assert persona["name"] in certificate
        assert persona["email"] in certificate
    assert "No handwritten-signature image was collected or stored" in certificate

    assert len(demo.raw_secrets) == len(PERSONAS) * 2
    for secret in demo.raw_secrets:
        assert secret not in whole
    assert "/approve?token=" not in whole

    assert demo.status_page().status_code == 200
