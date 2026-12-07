"""Local JWT issue and verification."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from jose import JWTError, jwt

from app.config import settings

TOKEN_HOURS = 12


def issue_access_token(*, patient_id: int, identity_subject: str) -> str:
    """Issue an HS256 access token for a patient."""
    now = datetime.now(tz=UTC)
    payload = {
        "sub": identity_subject,
        "patient_id": patient_id,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and verify a local access token."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
    except JWTError as exc:
        from app.exceptions import AuthenticationRequiredError

        raise AuthenticationRequiredError("Invalid or expired token") from exc
    return claims
