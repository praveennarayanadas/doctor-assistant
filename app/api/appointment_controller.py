"""Appointment API endpoints."""

import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import PatientContext, get_current_patient, get_uow
from app.application.book_appointment import BookAppointment
from app.application.cancel_appointment import CancelAppointment
from app.application.reschedule_appointment import RescheduleAppointment
from app.exceptions import ValidationError
from app.infrastructure.unit_of_work import UnitOfWork
from app.presenters import appointment_dict

router = APIRouter()


class BookRequest(BaseModel):
    """Direct booking request. Patient id comes from the token."""

    model_config = ConfigDict(extra="forbid")

    doctor_id: int = Field(gt=0)
    slot_id: int = Field(gt=0)
    confirmation: bool


def _idempotency_key(header: str | None) -> UUID | None:
    if not header:
        return None
    try:
        return UUID(header)
    except ValueError as exc:
        raise ValidationError("Idempotency-Key must be a UUID") from exc


@router.post("/appointments", tags=["Appointments"])
async def book_appointment(
    body: BookRequest,
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    """Book a new appointment."""
    appointment = await BookAppointment(uow).execute(
        doctor_id=body.doctor_id,
        slot_id=body.slot_id,
        patient_id=patient.patient_id,
        confirmation=body.confirmation,
        idempotency_key=_idempotency_key(idempotency_key),
        actor_subject=patient.identity_subject,
    )
    slot = await uow.slots.find_by_id(appointment.slot_id)
    return {
        "data": appointment_dict(appointment, slot),
        "meta": {"request_id": str(uuid.uuid4())},
    }


@router.delete("/appointments/{appointment_id}", tags=["Appointments"])
async def cancel_appointment(
    appointment_id: int,
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
    confirmation: bool = False,
    reason_code: str | None = None,
) -> dict:
    """Cancel an appointment owned by the authenticated patient."""
    appointment = await CancelAppointment(uow).execute(
        appointment_id=appointment_id,
        patient_id=patient.patient_id,
        confirmation=confirmation,
        reason_code=reason_code,
        actor_subject=patient.identity_subject,
    )
    slot = await uow.slots.find_by_id(appointment.slot_id)
    return {
        "data": appointment_dict(appointment, slot),
        "meta": {"request_id": str(uuid.uuid4())},
    }


@router.patch("/appointments/{appointment_id}", tags=["Appointments"])
async def reschedule_appointment(
    appointment_id: int,
    new_slot_id: int,
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
    confirmation: bool = False,
) -> dict:
    """Reschedule an appointment owned by the authenticated patient."""
    appointment = await RescheduleAppointment(uow).execute(
        appointment_id=appointment_id,
        new_slot_id=new_slot_id,
        patient_id=patient.patient_id,
        confirmation=confirmation,
        actor_subject=patient.identity_subject,
    )
    slot = await uow.slots.find_by_id(appointment.slot_id)
    return {
        "data": appointment_dict(appointment, slot),
        "meta": {"request_id": str(uuid.uuid4())},
    }
