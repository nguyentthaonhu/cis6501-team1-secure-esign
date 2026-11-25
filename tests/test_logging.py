"""Tests verifying Uvicorn access-log query-string redaction for tokens and codes."""
import logging

from uvicorn.logging import AccessFormatter

from app.logging_config import (
    SensitiveQueryParamFilter,
    install_access_log_redaction,
    redact_sensitive_query_params,
)


def test_redact_sensitive_query_params_masks_token_and_code():
    raw_token = "WQvADxgCql6wL-N-JmdBTqM0goli1ojPEdo9UGq0Ha4"
    assert (
        redact_sensitive_query_params(f"/approve?token={raw_token}")
        == "/approve?token=[REDACTED]"
    )
    assert (
        redact_sensitive_query_params(
            f"/approve?view=pdf&TOKEN={raw_token}&code=123456&page=1"
        )
        == "/approve?view=pdf&TOKEN=[REDACTED]&code=[REDACTED]&page=1"
    )
    assert redact_sensitive_query_params("/api/workflows/42") == "/api/workflows/42"


def test_uvicorn_access_logger_redacts_magic_link_token_with_access_formatter(caplog):
    install_access_log_redaction()
    # Calling twice must stay idempotent (only one filter instance attached).
    install_access_log_redaction()

    access_logger = logging.getLogger("uvicorn.access")
    filters = [f for f in access_logger.filters if isinstance(f, SensitiveQueryParamFilter)]
    assert len(filters) == 1

    raw_token = "SuperSecretMagicToken_1234567890abcdef"
    with caplog.at_level(logging.INFO, logger="uvicorn.access"):
        access_logger.info(
            '%s - "%s %s HTTP/%s" %d',
            "127.0.0.1:54321",
            "GET",
            f"/approve?token={raw_token}",
            "1.1",
            200,
        )

    assert len(caplog.records) == 1
    record = caplog.records[0]

    # Verify both standard formatting and Uvicorn's AccessFormatter redact the token.
    assert raw_token not in record.getMessage()
    assert "/approve?token=[REDACTED]" in record.getMessage()

    formatter = AccessFormatter(
        fmt='%(levelprefix)s %(client_addr)s - "%(request_line)s" %(status_code)s',
        use_colors=False,
    )
    formatted = formatter.format(record)
    assert raw_token not in formatted
    assert 'GET /approve?token=[REDACTED] HTTP/1.1' in formatted
    assert "200 OK" in formatted
