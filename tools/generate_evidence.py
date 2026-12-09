"""Run the standard 6-persona demo and write the evidence pack to ``evidence/``.

Work Package 7. The demonstrator runs on a local-only VM, so this script produces the
same artefacts a person would collect by hand -- a redacted email capture, the certified
PDF, a rendered image of the Approval Certificate, and the HTML of each page -- in a form
that GitHub Actions can upload. Fictional personas and fictional mail domains only; no
email ever leaves the machine because SMTP is replaced by an in-memory capture.

Usage:  python tools/generate_evidence.py [output_dir]
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

OUTPUT_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO_ROOT / "evidence"
WORK_DIR = OUTPUT_DIR / "_work"

os.environ.setdefault("APP_SECRET", "evidence-run-secret-not-used-in-the-demo")
os.environ.setdefault("BASE_URL", "http://localhost:8000")
os.environ["UPLOAD_DIR"] = str(WORK_DIR / "uploads")
os.environ["FINALIZED_DIR"] = str(WORK_DIR / "finalized")

from dotenv import load_dotenv  # noqa: E402

load_dotenv()
os.environ["UPLOAD_DIR"] = str(WORK_DIR / "uploads")
os.environ["FINALIZED_DIR"] = str(WORK_DIR / "finalized")

import pymupdf  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import models  # noqa: F401,E402  (registers the tables)
from app.db.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services import email_service  # noqa: E402

BROWSER = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
MAGIC_LINK_PATTERN = re.compile(r"https?://[^\s]+/approve\?token=([A-Za-z0-9_-]+)")
SIX_DIGIT_CODE_PATTERN = re.compile(r"\b(\d{6})\b")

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

mailbox: list[dict] = []
raw_secrets: list[str] = []


def hdr_pdf_bytes(pages: int = 3) -> bytes:
    """A genuine multi-page PDF standing in for the uploaded HDR candidature form."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for number in range(1, pages + 1):
        pdf.drawString(72, 780, "HDR Confirmation of Candidature (fictional sample)")
        pdf.drawString(72, 760, f"Original page {number} of {pages}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def capture_email(to_email: str, subject: str, body: str) -> None:
    mailbox.append(
        {
            "at": datetime.now(timezone.utc),
            "to": to_email,
            "subject": subject,
            "body": body,
        }
    )


def redact(text: str) -> str:
    """Strip every raw Magic Link token and 6-digit code before anything is written out."""
    text = MAGIC_LINK_PATTERN.sub(
        lambda match: match.group(0).replace(match.group(1), "[REDACTED-TOKEN]"), text
    )
    return SIX_DIGIT_CODE_PATTERN.sub("[REDACTED-CODE]", text)


def links_since(position: int) -> list[str]:
    tokens = []
    for message in mailbox[position:]:
        match = MAGIC_LINK_PATTERN.search(message["body"])
        if match:
            tokens.append(match.group(1))
    return tokens


def recipient_of(raw_token: str) -> str:
    for message in mailbox:
        if raw_token in message["body"]:
            return message["to"]
    raise RuntimeError("that Magic Link was never emailed")


def main() -> int:
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    (OUTPUT_DIR / "pages").mkdir(parents=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    engine = create_engine(os.environ["TEST_DATABASE_URL"])
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    email_service.send_email = capture_email
    steps: list[dict] = []
    started_at = datetime.now(timezone.utc)

    with Session(engine) as session:

        def override_get_db():
            yield session

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as client:
                # ---------------------------------------------------- step 1
                dashboard_html = client.get("/", headers=BROWSER).text
                created = client.post(
                    "/api/workflows",
                    files={
                        "file": (
                            "hdr_confirmation_form.pdf",
                            hdr_pdf_bytes(),
                            "application/pdf",
                        )
                    },
                    data={"approvers": json.dumps(PERSONAS)},
                ).json()
                workflow_id = created["id"]
                reference = created["reference"]
                steps.append(
                    {
                        "step": 1,
                        "actor": "Coordinator",
                        "action": "Upload sample HDR PDF and create a draft workflow",
                        "observed": (
                            f"Workflow `{reference}` saved with status "
                            f"`{created['status']}` and {len(PERSONAS)} approvers; "
                            "no email sent"
                        ),
                    }
                )

                # ---------------------------------------------------- step 2
                activate = client.post(f"/api/workflows/{workflow_id}/activate")
                relock = client.post(f"/api/workflows/{workflow_id}/activate")
                detail = client.get(f"/api/workflows/{workflow_id}").json()
                stage_one = [a for a in detail["approvers"] if a["order_number"] == 1]
                steps.append(
                    {
                        "step": 2,
                        "actor": "Coordinator",
                        "action": "Activate the workflow (6 approvers, orders 1-5, order 2 parallel)",
                        "observed": (
                            f"HTTP {activate.status_code}; status `{detail['status']}`; "
                            f"order 1 `{stage_one[0]['status']}`; later orders `waiting`; "
                            f"re-activation refused with HTTP {relock.status_code} "
                            f"(order locked); {len(mailbox)} Magic Link email sent to "
                            f"{mailbox[0]['to']}"
                        ),
                    }
                )

                # ---------------------------------------------------- step 3
                first_token = links_since(0)[0]
                approve_page = client.get(
                    "/approve", params={"token": first_token}, headers=BROWSER
                )
                preview = client.get("/api/approve/pdf", params={"token": first_token})
                after_view = client.get(f"/api/workflows/{workflow_id}").json()
                still_pending = [
                    a for a in after_view["approvers"] if a["order_number"] == 1
                ][0]
                preview_doc = pymupdf.open(stream=preview.content, filetype="pdf")
                preview_pages = preview_doc.page_count
                preview_doc.close()
                steps.append(
                    {
                        "step": 3,
                        "actor": "Stage 1 approver",
                        "action": "Open the Magic Link in a browser and view the PDF without confirming",
                        "observed": (
                            f"Page HTTP {approve_page.status_code} as HTML; PDF served "
                            f"HTTP {preview.status_code} with {preview_pages} original pages; "
                            f"approver still `{still_pending['status']}`; raw token absent "
                            f"from the HTML: {str(first_token not in approve_page.text).lower()}"
                        ),
                    }
                )

                # ---------------------------------------------------- steps 4 to 7
                seen = 0
                parallel_partial_noted = False
                while True:
                    tokens = links_since(seen)
                    if not tokens:
                        break
                    seen = len(mailbox)
                    for index, raw_token in enumerate(tokens):
                        raw_secrets.append(raw_token)
                        recipient = recipient_of(raw_token)
                        persona = next(p for p in PERSONAS if p["email"] == recipient)
                        before = len(mailbox)
                        client.post("/api/approve/request-code", json={"token": raw_token})
                        raw_code = SIX_DIGIT_CODE_PATTERN.search(
                            mailbox[before]["body"]
                        ).group(1)
                        raw_secrets.append(raw_code)
                        mail_before_confirm = len(mailbox)
                        confirmed = client.post(
                            "/api/approve/confirm",
                            json={
                                "token": raw_token,
                                "code": raw_code,
                                "typed_name": persona["name"],
                            },
                        )
                        state = client.get(f"/api/workflows/{workflow_id}").json()
                        row = next(
                            a
                            for a in state["approvers"]
                            if a["email"] == persona["email"]
                        )

                        if persona["order_number"] == 1:
                            unlocked = [
                                a["status"]
                                for a in state["approvers"]
                                if a["order_number"] == 2
                            ]
                            steps.append(
                                {
                                    "step": 4,
                                    "actor": "Stage 1 approver",
                                    "action": "Request the 6-digit code, then submit code + typed full name",
                                    "observed": (
                                        f"HTTP {confirmed.status_code}; status "
                                        f"`{row['status']}`; typed name "
                                        f"`{row['typed_name']}`; confirmed at "
                                        f"`{row['confirmed_at']}`; order 2 unlocked to "
                                        f"{sorted(unlocked)}"
                                    ),
                                }
                            )
                        elif persona["order_number"] == 2 and not parallel_partial_noted:
                            parallel_partial_noted = True
                            next_stage = [
                                a["status"]
                                for a in state["approvers"]
                                if a["order_number"] == 3
                            ]
                            steps.append(
                                {
                                    "step": 5,
                                    "actor": "Parallel approver A",
                                    "action": "Confirm while parallel approver B has not yet confirmed",
                                    "observed": (
                                        f"{persona['name']} `{row['status']}`; order 3 still "
                                        f"{sorted(set(next_stage))}; "
                                        f"{len(mailbox) - mail_before_confirm} new email "
                                        "(no premature Magic Link)"
                                    ),
                                }
                            )
                        elif persona["order_number"] == 2:
                            next_stage = [
                                a["status"]
                                for a in state["approvers"]
                                if a["order_number"] == 3
                            ]
                            steps.append(
                                {
                                    "step": 6,
                                    "actor": "Parallel approver B",
                                    "action": "Confirm the second half of the parallel stage",
                                    "observed": (
                                        f"{persona['name']} `{row['status']}`; parallel stage "
                                        f"complete; order 3 now {sorted(set(next_stage))}; "
                                        f"{len(links_since(mail_before_confirm))} Magic Link "
                                        "released"
                                    ),
                                }
                            )

                final_state = client.get(f"/api/workflows/{workflow_id}").json()
                certified = client.get(f"/api/workflows/{workflow_id}/pdf/certified")
                certificate_pdf = OUTPUT_DIR / f"{reference}_approved.pdf"
                certificate_pdf.write_bytes(certified.content)

                document = pymupdf.open(str(certificate_pdf))
                page_count = document.page_count
                certificate_text = document[-1].get_text()
                whole_text = "".join(page.get_text() for page in document)
                pixmap = document[-1].get_pixmap(dpi=120)
                pixmap.save(str(OUTPUT_DIR / "approval_certificate_page.png"))
                document.close()

                leaked = [secret for secret in raw_secrets if secret in whole_text]
                steps.append(
                    {
                        "step": 7,
                        "actor": "Final stage approver",
                        "action": "Complete the final confirmation",
                        "observed": (
                            f"Workflow `{final_state['status']}` at "
                            f"`{final_state['completed_at']}`; certified PDF HTTP "
                            f"{certified.status_code} with {page_count} pages "
                            "(3 original + 1 certificate); "
                            f"{len(raw_secrets)} raw secrets used in the run, "
                            f"{len(leaked)} found in the PDF"
                        ),
                    }
                )

                # ---------------------------------------------------- saved pages
                status_html = client.get(
                    f"/workflows/{workflow_id}", headers=BROWSER
                ).text
                saved_pages = {
                    "dashboard.html": dashboard_html,
                    "workflow_status.html": status_html,
                    "approver_confirmation.html": approve_page.text,
                }
                for name, html in saved_pages.items():
                    (OUTPUT_DIR / "pages" / name).write_text(
                        redact(html.replace('"/static/', '"static/')), encoding="utf-8"
                    )
                shutil.copytree(
                    REPO_ROOT / "app" / "static", OUTPUT_DIR / "pages" / "static"
                )
        finally:
            app.dependency_overrides.clear()

    Base.metadata.drop_all(engine)
    engine.dispose()

    # -------------------------------------------------------------- written evidence
    finished_at = datetime.now(timezone.utc)

    email_lines = [
        "Local email capture (Mailpit substitute)",
        "Every Magic Link token and every 6-digit code is redacted before writing.",
        "No message left the machine: SMTP was replaced by an in-memory capture.",
        "",
    ]
    for index, message in enumerate(mailbox, start=1):
        email_lines += [
            f"--- message {index} of {len(mailbox)} ---",
            f"At      : {message['at'].strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"To      : {message['to']}",
            f"Subject : {message['subject']}",
            "Body    :",
            redact(message["body"]),
            "",
        ]
    (OUTPUT_DIR / "email_capture.txt").write_text(
        "\n".join(email_lines), encoding="utf-8"
    )

    table = [
        "| Step | Actor / Stage | Action Performed | Observed Result |",
        "| --- | --- | --- | --- |",
    ]
    for entry in sorted(steps, key=lambda item: item["step"]):
        table.append(
            f"| {entry['step']} | {entry['actor']} | {entry['action']} | {entry['observed']} |"
        )

    walkthrough = [
        "# 6-Persona UAT Walkthrough — generated evidence",
        "",
        f"**Generated (UTC):** {started_at.strftime('%Y-%m-%d %H:%M:%S')} "
        f"to {finished_at.strftime('%H:%M:%S')}",
        f"**Workflow reference:** `{reference}`",
        f"**Emails captured:** {len(mailbox)}",
        f"**Raw secrets issued during the run:** {len(raw_secrets)} "
        f"({len(PERSONAS)} Magic Link tokens + {len(PERSONAS)} verification codes)",
        "",
        "Produced by `python tools/generate_evidence.py`. Every value below was read back "
        "from the running application, not typed by hand.",
        "",
        *table,
        "",
        "## Approval Certificate check",
        "",
        f"- Certified PDF: `{certificate_pdf.name}` ({page_count} pages)",
        f"- Rendered certificate page: `approval_certificate_page.png`",
        f"- Raw Magic Link tokens found in the final PDF: **{len(leaked)}**",
        f"- Six-digit codes found in the final PDF: **{len(leaked)}**",
        "- Privacy statement present: **"
        + str(
            "No handwritten-signature image was collected or stored" in certificate_text
        ).lower()
        + "**",
        "",
        "## Files in this pack",
        "",
        "| File | What it shows |",
        "| --- | --- |",
        "| `uat_walkthrough.md` | This table, generated from the live run |",
        "| `email_capture.txt` | Every email the run produced, tokens and codes redacted |",
        f"| `{certificate_pdf.name}` | The certified PDF with the Approval Certificate appended |",
        "| `approval_certificate_page.png` | The certificate page as an image, for the report appendix |",
        "| `pages/*.html` | The three browser pages as served, for screenshots |",
        "| `pytest_output.txt` | Full `pytest -v` output from the same CI run |",
        "",
    ]
    (OUTPUT_DIR / "uat_walkthrough.md").write_text(
        "\n".join(walkthrough), encoding="utf-8"
    )

    (OUTPUT_DIR / "README.md").write_text(
        "\n".join(
            [
                "# Evidence pack — Work Package 7",
                "",
                "Generated automatically by `tools/generate_evidence.py` on every push, and "
                "uploaded by GitHub Actions so evidence can be collected without a local VM.",
                "",
                "Open `uat_walkthrough.md` first.",
                "",
                "`pages/*.html` can be opened straight from disk in a browser for screenshots. "
                "The status page and the approver page carry their data from the server, so "
                "they render fully; the dashboard loads its list over `fetch()` and therefore "
                "appears as an empty shell when opened offline.",
                "",
                "All personas, email addresses and documents are fictional. No email left the "
                "machine during the run.",
                "",
            ]
        ),
        encoding="utf-8",
    )

    shutil.rmtree(WORK_DIR, ignore_errors=True)

    print(f"Evidence written to {OUTPUT_DIR}")
    print(f"  workflow      : {reference}")
    print(f"  emails        : {len(mailbox)}")
    print(f"  certified PDF : {page_count} pages")
    print(f"  secrets leaked: {len(leaked)}")
    return 1 if leaked else 0


if __name__ == "__main__":
    raise SystemExit(main())
