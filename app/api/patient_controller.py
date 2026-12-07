"""Patient API endpoints."""

import uuid

from fastapi import APIRouter, Depends

from app.api.deps import PatientContext, get_current_patient, get_uow
from app.application.appointment_queries import GetPatientAppointments
from app.infrastructure.unit_of_work import UnitOfWork
from app.presenters import appointment_dict

router = APIRouter()


@router.get("/patients/me", tags=["Patients"])
async def get_patient_profile(
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """Get the authenticated patient's profile."""
    record = await uow.patients.find_by_id(patient.patient_id)
    if record is None:
        from app.exceptions import AuthenticationRequiredError

        raise AuthenticationRequiredError("Patient not found")
    return {
        "data": {
            "patient_id": record.patient_id,
            "full_name": record.full_name,
            "email": record.email,
            "mobile": record.mobile,
            "status": record.status,
            "created_at": record.created_at.isoformat() if record.created_at else None,
        },
        "meta": {"request_id": str(uuid.uuid4())},
    }


@router.get("/patients/me/appointments", tags=["Patients"])
async def get_patient_appointments(
    patient: PatientContext = Depends(get_current_patient),
    limit: int = 10,
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """Get the authenticated patient's appointments."""
    appointments = await GetPatientAppointments(uow).execute(patient.patient_id, limit=limit)
    payload = []
    for appointment in appointments:
        slot = await uow.slots.find_by_id(appointment.slot_id)
        payload.append(appointment_dict(appointment, slot))
    return {
        "data": {"appointments": payload},
        "meta": {"request_id": str(uuid.uuid4())},
    }
