"""Shared Jinja2 template engine, static folder path, and display helpers for browser pages."""
from datetime import datetime, timezone
import os
from pathlib import Path

from fastapi.templating import Jinja2Templates

APP_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = APP_DIR / "templates"
STATIC_DIR = APP_DIR / "static"

# Autoescaping is on for .html templates, so names and filenames typed by users
# are always rendered as text, never as HTML.
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def format_utc(value: datetime | None) -> str:
    """Render a timestamp as '08 Oct 2026, 00:42 UTC' (empty string when missing)."""
    if value is None:
        return ""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%d %b %Y, %H:%M UTC")


templates.env.filters["utc"] = format_utc
templates.env.globals["mailpit_url"] = os.getenv("MAILPIT_UI_URL", "http://localhost:8025")
