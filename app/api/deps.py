"""Shared FastAPI dependencies."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from dataclasses import dataclass

from fastapi import Header

from app.exceptions import AuthenticationRequiredError
from app.infrastructure.unit_of_work import UnitOfWork, get_unit_of_work
from app.security.tokens import decode_access_token


@dataclass(frozen=True)
class PatientContext:
    """Authenticated patient taken from the access token."""

    patient_id: int
    identity_subject: str
    full_name: str
    email: str | None


async def get_uow() -> AsyncGenerator[UnitOfWork, None]:
    """Yield a unit of work that commits on success and rolls back on error."""
    async with get_unit_of_work() as uow:
        yield uow


def _bearer_token(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthenticationRequiredError("Authentication required")
    token = authorization.split(" ", maxsplit=1)[1].strip()
    if not token:
        raise AuthenticationRequiredError("Authentication required")
    return token


async def get_current_patient(
    authorization: str | None = Header(default=None),
) -> PatientContext:
    """Load the patient named by a valid local JWT."""
    claims = decode_access_token(_bearer_token(authorization))
    subject = str(claims.get("sub") or "")
    try:
        claimed_id = int(claims["patient_id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AuthenticationRequiredError("Invalid or expired token") from exc

    async with get_unit_of_work() as uow:
        patient = await uow.patients.find_by_identity_subject(subject)

    if patient is None or patient.status != "active" or patient.patient_id != claimed_id:
        raise AuthenticationRequiredError("Invalid or expired token")

    return PatientContext(
        patient_id=patient.patient_id,
        identity_subject=patient.identity_subject,
        full_name=patient.full_name,
        email=patient.email,
    )
