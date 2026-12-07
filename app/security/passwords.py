"""Local password hashing."""

from __future__ import annotations

import hashlib
import secrets

_ALGO = "pbkdf2_sha256"
_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    """Hash a password for storage."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _ITERATIONS)
    return f"{_ALGO}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Return True when the password matches the stored hash."""
    try:
        algo, salt, digest = stored.split("$", maxsplit=2)
    except ValueError:
        return False
    if algo != _ALGO:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _ITERATIONS).hex()
    return secrets.compare_digest(check, digest)
