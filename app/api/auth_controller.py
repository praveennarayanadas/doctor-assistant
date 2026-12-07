"""Local login."""

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import get_uow
from app.exceptions import AuthenticationRequiredError
from app.infrastructure.unit_of_work import UnitOfWork
from app.security.passwords import verify_password
from app.security.tokens import issue_access_token

router = APIRouter()


class LoginRequest(BaseModel):
    """Email and password for the local patient account."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=200)


@router.post("/auth/login", tags=["Auth"])
async def login(
    body: LoginRequest,
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """Issue a local JWT for an active patient."""
    patient = await uow.patients.find_by_email(body.email)
    if (
        patient is None
        or patient.status != "active"
        or not verify_password(body.password, patient.password_hash)
    ):
        raise AuthenticationRequiredError("Email or password is incorrect")

    token = issue_access_token(
        patient_id=patient.patient_id,
        identity_subject=patient.identity_subject,
    )
    return {
        "data": {
            "access_token": token,
            "token_type": "bearer",
            "patient_id": patient.patient_id,
            "full_name": patient.full_name,
        },
        "meta": {"request_id": str(uuid.uuid4())},
    }
