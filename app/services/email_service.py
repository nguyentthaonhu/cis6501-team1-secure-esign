"""Local SMTP email delivery service targeting Mailpit."""
from email.message import EmailMessage
import os
import smtplib


def send_email(to_email: str, subject: str, body: str) -> None:
    """Send a plain-text email via the configured local SMTP server (Mailpit)."""
    smtp_host = os.getenv("SMTP_HOST", "localhost")
    smtp_port = int(os.getenv("SMTP_PORT", "1025"))
    mail_from = os.getenv("MAIL_FROM", "no-reply@uni2sq.edu.au")

    message = EmailMessage()
    message["From"] = mail_from
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.send_message(message)
