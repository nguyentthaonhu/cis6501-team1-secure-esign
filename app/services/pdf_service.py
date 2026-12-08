"""Approval Certificate generation and appending, decoupled from the database layer."""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

APPROVAL_METHOD_STATEMENT = (
    "Typed-name confirmation using a single-use Magic Link and a separate "
    "six-digit code delivered to the nominated email address"
)
PRIVACY_STATEMENT = "No handwritten-signature image was collected or stored"

PAGE_WIDTH, PAGE_HEIGHT = A4
LEFT_MARGIN = 54.0
RIGHT_MARGIN = 54.0
TOP_MARGIN = 54.0
BOTTOM_MARGIN = 48.0
CONTENT_WIDTH = PAGE_WIDTH - LEFT_MARGIN - RIGHT_MARGIN
AVAILABLE_HEIGHT = PAGE_HEIGHT - TOP_MARGIN - BOTTOM_MARGIN

FONT_REGULAR = "Helvetica"
FONT_BOLD = "Helvetica-Bold"

# name -> (font size, line leading) at full scale
STYLES = {
    "title": (16.0, 21.0),
    "subtitle": (8.5, 12.0),
    "heading": (10.5, 15.0),
    "body": (9.0, 11.5),
    "small": (8.0, 10.5),
}


def _format_utc(value: datetime | str | None) -> str:
    """Render a timestamp as an explicit UTC string, or a placeholder when absent."""
    if value is None:
        return "Not recorded"
    if isinstance(value, str):
        return value
    moment = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%d %B %Y, %H:%M:%S UTC")


def _wrap(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    """Break one line into as many lines as the available width requires."""
    if stringWidth(text, font_name, font_size) <= max_width:
        return [text]

    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}".strip()
        if not current or stringWidth(candidate, font_name, font_size) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _content_items(workflow_data: dict) -> list[dict]:
    """Describe the certificate as an ordered list of drawable items, free of layout maths."""
    approvals = workflow_data.get("approvals") or []
    items: list[dict] = [
        {"text": "APPROVAL CERTIFICATE", "style": "title", "bold": True},
        {
            "text": "Secure Sequential E-Approval Demonstrator - CIS6501 Team 1",
            "style": "subtitle",
        },
        {"rule": True},
        {"text": "1. Document details", "style": "heading", "bold": True},
        {"text": f"Workflow reference: {workflow_data.get('reference', '')}"},
        {"text": f"Original filename: {workflow_data.get('original_filename', '')}"},
        {"text": f"Workflow status: {workflow_data.get('status', '')}"},
        {"text": f"Completed at: {_format_utc(workflow_data.get('completed_at'))}"},
        {"gap": 6.0},
        {
            "text": f"2. Approver details and 3. Confirmation details - {len(approvals)} approvers",
            "style": "heading",
            "bold": True,
        },
    ]

    for approval in approvals:
        items.append({"gap": 3.0})
        items.append(
            {
                "text": (
                    f"Order {approval.get('order_number', '')} - {approval.get('name', '')}"
                    f" - {approval.get('role', '')}"
                ),
                "bold": True,
            }
        )
        items.append(
            {
                "text": (
                    f"Nominated email: {approval.get('email', '')}   |   "
                    f"Typed name: {approval.get('typed_name', '')}   |   "
                    f"Status: {approval.get('status', '')}"
                ),
                "indent": 12.0,
            }
        )
        items.append(
            {
                "text": (
                    f"Confirmed at: {_format_utc(approval.get('confirmed_at'))}   |   "
                    f"5. Audit: approver ID {approval.get('approver_id', '')}, "
                    f"confirmation event ID {approval.get('auth_token_id', '')}"
                ),
                "indent": 12.0,
            }
        )

    items.extend(
        [
            {"gap": 6.0},
            {"rule": True},
            {"text": "4. Approval method", "style": "heading", "bold": True},
            {"text": APPROVAL_METHOD_STATEMENT},
            {"gap": 4.0},
            {"text": "6. Privacy statement", "style": "heading", "bold": True},
            {"text": PRIVACY_STATEMENT},
            {"gap": 4.0},
            {
                "text": (
                    "Generated from database records only. Produced by a student feasibility "
                    "demonstrator; this is not a legally certified electronic signature."
                ),
                "style": "small",
            },
        ]
    )
    return items


def _lay_out(items: list[dict], scale: float) -> tuple[list[tuple], float]:
    """Resolve items into drawable lines at a given scale and report the height used."""
    drawn: list[tuple] = []
    height = 0.0

    for item in items:
        if item.get("gap"):
            height += item["gap"] * scale
            drawn.append(("gap", item["gap"] * scale))
            continue
        if item.get("rule"):
            height += 9.0 * scale
            drawn.append(("rule", 9.0 * scale))
            continue

        size, leading = STYLES[item.get("style", "body")]
        size *= scale
        leading *= scale
        font = FONT_BOLD if item.get("bold") else FONT_REGULAR
        indent = item.get("indent", 0.0) * scale
        for line in _wrap(item["text"], font, size, CONTENT_WIDTH - indent):
            drawn.append(("text", line, font, size, leading, indent))
            height += leading

    return drawn, height


def build_certificate_pdf(workflow_data: dict) -> bytes:
    """Return the bytes of a one-page Approval Certificate built from plain data."""
    items = _content_items(workflow_data)

    scale = 1.0
    drawn, height = _lay_out(items, scale)
    while height > AVAILABLE_HEIGHT and scale > 0.55:
        scale -= 0.05
        drawn, height = _lay_out(items, scale)

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setTitle(f"Approval Certificate - {workflow_data.get('reference', '')}")

    y = PAGE_HEIGHT - TOP_MARGIN
    for entry in drawn:
        if entry[0] == "gap":
            y -= entry[1]
        elif entry[0] == "rule":
            pdf.setLineWidth(0.5)
            pdf.line(LEFT_MARGIN, y + 4, PAGE_WIDTH - RIGHT_MARGIN, y + 4)
            y -= entry[1]
        else:
            _, line, font, size, leading, indent = entry
            pdf.setFont(font, size)
            pdf.drawString(LEFT_MARGIN + indent, y, line)
            y -= leading

    pdf.save()
    return buffer.getvalue()


def append_approval_certificate(
    input_pdf_path: str,
    output_pdf_path: str,
    workflow_data: dict,
) -> str:
    """Append an Approval Certificate to a copy of the original PDF and return the new path."""
    certificate_bytes = build_certificate_pdf(workflow_data)

    destination = Path(output_pdf_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    source_document = pymupdf.open(input_pdf_path)
    certificate_document = pymupdf.open(stream=certificate_bytes, filetype="pdf")
    try:
        source_document.insert_pdf(certificate_document)
        source_document.save(str(destination))
    finally:
        certificate_document.close()
        source_document.close()

    return str(destination)
