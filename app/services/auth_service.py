"""Cryptographic helpers for Magic Link tokens and 6-digit verification codes.

Raw tokens and verification codes must never be stored or logged.
"""
import hashlib
import hmac
import os
import secrets


def _get_app_secret() -> bytes:
    """Return the configured APP_SECRET bytes for HMAC signing."""
    secret = os.environ.get("APP_SECRET", "")
    if not secret:
        raise ValueError("APP_SECRET environment variable must be set and non-empty")
    return secret.encode("utf-8")


def _hash_verification_code(code: str) -> str:
    """Return the HMAC-SHA256 hex digest of a verification code under APP_SECRET."""
    return hmac.new(
        _get_app_secret(),
        code.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def hash_magic_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a raw Magic Link token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_magic_token() -> tuple[str, str]:
    """Generate a URL-safe Magic Link token and its SHA-256 hex digest."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_magic_token(raw_token)
    return raw_token, token_hash


def generate_verification_code() -> tuple[str, str]:
    """Generate a zero-padded 6-digit code and its HMAC-SHA256 hex digest."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    code_hash = _hash_verification_code(code)
    return code, code_hash


def verify_code(submitted_code: str, stored_hash: str) -> bool:
    """Verify a submitted 6-digit code against a stored HMAC-SHA256 hash in constant time."""
    if len(submitted_code) != 6 or not submitted_code.isascii() or not submitted_code.isdigit():
        return False
    computed_hash = _hash_verification_code(submitted_code)
    return hmac.compare_digest(computed_hash, stored_hash)
