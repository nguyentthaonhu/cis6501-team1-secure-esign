"""Unit tests for cryptographic auth helpers and local SMTP email service."""
from email.message import EmailMessage
import hashlib
import hmac
import logging
import secrets
import smtplib

import pytest

from app.services import auth_service, email_service


def test_generate_magic_token_format_hash_and_randomness(caplog):
    with caplog.at_level(logging.DEBUG):
        tokens = [auth_service.generate_magic_token() for _ in range(20)]

    raw_tokens = [raw for raw, _ in tokens]
    token_hashes = [digest for _, digest in tokens]

    assert len(set(raw_tokens)) == 20
    assert len(set(token_hashes)) == 20

    for raw_token, token_hash in tokens:
        assert len(raw_token) >= 32
        assert len(token_hash) == 64
        assert raw_token != token_hash
        assert token_hash == hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        assert token_hash == auth_service.hash_magic_token(raw_token)
        assert raw_token not in caplog.text


def test_hash_magic_token_is_deterministic_sha256_hex():
    raw_token = "sample-magic-link-token-value"
    expected = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    digest = auth_service.hash_magic_token(raw_token)

    assert len(digest) == 64
    assert digest == expected
    assert digest == auth_service.hash_magic_token(raw_token)


def test_generate_verification_code_format_hmac_and_randomness(monkeypatch, caplog):
    monkeypatch.setenv("APP_SECRET", "test-secret-for-unit-tests-only")

    with caplog.at_level(logging.DEBUG):
        generated = [auth_service.generate_verification_code() for _ in range(20)]

    codes = [code for code, _ in generated]
    assert len(set(codes)) > 1

    for code, code_hash in generated:
        assert len(code) == 6
        assert code.isascii() and code.isdigit()
        assert len(code_hash) == 64
        expected = hmac.new(
            b"test-secret-for-unit-tests-only",
            code.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        assert code_hash == expected
        assert code not in caplog.text


def test_generate_verification_code_preserves_leading_zeros(monkeypatch):
    monkeypatch.setenv("APP_SECRET", "test-secret-for-unit-tests-only")
    monkeypatch.setattr(secrets, "randbelow", lambda _: 42)

    code, code_hash = auth_service.generate_verification_code()

    assert code == "000042"
    assert auth_service.verify_code("000042", code_hash) is True


def test_verify_code_valid_and_invalid_cases(monkeypatch, caplog):
    monkeypatch.setenv("APP_SECRET", "primary-test-secret")
    code, code_hash = auth_service.generate_verification_code()

    wrong_code = f"{(int(code) + 1) % 1_000_000:06d}"

    with caplog.at_level(logging.DEBUG):
        assert auth_service.verify_code(code, code_hash) is True
        assert auth_service.verify_code(wrong_code, code_hash) is False
        assert auth_service.verify_code(f" {code}", code_hash) is False
        assert auth_service.verify_code(code[:5], code_hash) is False
        assert auth_service.verify_code("abcdef", code_hash) is False
        assert auth_service.verify_code(code, "0" * 64) is False

    # Changing APP_SECRET must invalidate verification against the previous hash.
    monkeypatch.setenv("APP_SECRET", "different-test-secret")
    assert auth_service.verify_code(code, code_hash) is False
    assert code not in caplog.text


def test_verify_code_uses_constant_time_compare_digest(monkeypatch):
    monkeypatch.setenv("APP_SECRET", "constant-time-secret")
    code, code_hash = auth_service.generate_verification_code()

    called = {"count": 0}
    real_compare = hmac.compare_digest

    def spy_compare(a, b):
        called["count"] += 1
        return real_compare(a, b)

    monkeypatch.setattr(hmac, "compare_digest", spy_compare)

    assert auth_service.verify_code(code, code_hash) is True
    assert called["count"] == 1


def test_verification_code_helpers_require_app_secret(monkeypatch):
    monkeypatch.delenv("APP_SECRET", raising=False)

    with pytest.raises(ValueError, match="APP_SECRET"):
        auth_service.generate_verification_code()

    with pytest.raises(ValueError, match="APP_SECRET"):
        auth_service.verify_code("123456", "0" * 64)


def test_send_email_dispatches_via_configured_smtp(monkeypatch, caplog):
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PORT", "2525")
    monkeypatch.setenv("MAIL_FROM", "approvals@uni2sq.edu.au")

    captured = {}

    class FakeSMTP:
        def __init__(self, host, port):
            captured["host"] = host
            captured["port"] = port

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            captured["closed"] = True
            return False

        def send_message(self, message):
            captured["message"] = message

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    secret_body = "Your fictional verification code is 654321."
    with caplog.at_level(logging.DEBUG):
        email_service.send_email(
            to_email="alex.chen@uni2sq.edu.au",
            subject="Approval Verification Code",
            body=secret_body,
        )

    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 2525
    assert captured["closed"] is True

    sent = captured["message"]
    assert isinstance(sent, EmailMessage)
    assert sent["From"] == "approvals@uni2sq.edu.au"
    assert sent["To"] == "alex.chen@uni2sq.edu.au"
    assert sent["Subject"] == "Approval Verification Code"
    assert secret_body in sent.get_content()
    assert "654321" not in caplog.text


def test_send_email_uses_default_mailpit_settings(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_PORT", raising=False)
    monkeypatch.delenv("MAIL_FROM", raising=False)

    captured = {}

    class FakeSMTP:
        def __init__(self, host, port):
            captured["host"] = host
            captured["port"] = port

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def send_message(self, message):
            captured["message"] = message

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    email_service.send_email(
        to_email="priya.nair@uni2sq.edu.au",
        subject="Action Required: Document Approval",
        body="Review document at http://localhost:8000/approve?token=example",
    )

    assert captured["host"] == "localhost"
    assert captured["port"] == 1025
    assert captured["message"]["From"] == "no-reply@uni2sq.edu.au"
