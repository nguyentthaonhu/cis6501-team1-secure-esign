"""Logging filters to prevent raw Magic Link tokens or codes from appearing in access logs."""
import logging
import re

_SENSITIVE_QUERY_RE = re.compile(
    r"([?&](?:token|code)=)([^&\s\"'#]+)",
    flags=re.IGNORECASE,
)


def redact_sensitive_query_params(text: str) -> str:
    """Replace sensitive query parameter values (token, code) with [REDACTED]."""
    return _SENSITIVE_QUERY_RE.sub(r"\1[REDACTED]", text)


class SensitiveQueryParamFilter(logging.Filter):
    """Log filter that redacts sensitive query parameters from Uvicorn access log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_sensitive_query_params(record.msg)

        if isinstance(record.args, tuple):
            record.args = tuple(
                redact_sensitive_query_params(arg) if isinstance(arg, str) else arg
                for arg in record.args
            )
        elif isinstance(record.args, dict):
            record.args = {
                key: redact_sensitive_query_params(val) if isinstance(val, str) else val
                for key, val in record.args.items()
            }

        return True


def install_access_log_redaction() -> None:
    """Attach SensitiveQueryParamFilter idempotently to the uvicorn.access logger."""
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, SensitiveQueryParamFilter) for f in access_logger.filters):
        access_logger.addFilter(SensitiveQueryParamFilter())
