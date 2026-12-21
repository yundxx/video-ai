from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from typing import Tuple

PBKDF2_ITERATIONS = 600_000
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(value: str) -> str:
    return value.strip().lower()


def is_valid_email(value: str) -> bool:
    return bool(_EMAIL_RE.fullmatch(normalize_email(value)))


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def hash_password(password: str, *, iterations: int = PBKDF2_ITERATIONS) -> str:
    if len(password) < 10:
        raise ValueError("password must contain at least 10 characters")
    if iterations < 100_000:
        raise ValueError("PBKDF2 iterations are below the safety floor")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, iterations_text, salt_text, digest_text = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iterations_text)
        padding = "=" * (-len(salt_text) % 4)
        salt = base64.urlsafe_b64decode(salt_text + padding)
        expected = base64.urlsafe_b64decode(digest_text + "=" * (-len(digest_text) % 4))
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_secret() -> str:
    return _b64(os.urandom(32))


def encode_refresh_token(tenant_id: str, token_id: str, secret: str) -> str:
    return f"rt.{tenant_id}.{token_id}.{secret}"


def parse_refresh_token(token: str) -> Tuple[str, str, str]:
    parts = token.split(".")
    if len(parts) != 4 or parts[0] != "rt" or not parts[1] or not parts[2] or len(parts[3]) < 20:
        raise ValueError("malformed refresh token")
    return parts[1], parts[2], parts[3]


def encode_invitation_token(invitation_id: str, secret: str) -> str:
    return f"inv.{invitation_id}.{secret}"


def parse_invitation_token(token: str) -> Tuple[str, str]:
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "inv" or not parts[1] or len(parts[2]) < 20:
        raise ValueError("malformed invitation token")
    return parts[1], parts[2]
