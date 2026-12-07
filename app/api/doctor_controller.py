"""Doctor API endpoints."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends

from app.api.deps import PatientContext, get_current_patient, get_uow
from app.application.check_availability import CheckAvailability
from app.application.search_doctors import SearchDoctors
from app.exceptions import DoctorNotFoundError, ValidationError
from app.infrastructure.unit_of_work import UnitOfWork
from app.presenters import doctor_dict, slot_dict

router = APIRouter()


@router.get("/doctors", tags=["Doctors"])
async def get_doctors(
    specialty: str,
    patient: PatientContext = Depends(get_current_patient),
    location_id: int | None = None,
    consultation_mode: str | None = None,
    limit: int = 10,
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """Search for doctors by specialty and optional location."""
    del patient
    if consultation_mode not in {None, "in_person", "video"}:
        raise ValidationError("consultation_mode must be in_person or video")
    doctors = await SearchDoctors(uow).execute(
        specialty=specialty,
        location_id=location_id,
        consultation_mode=consultation_mode,
        limit=limit,
    )
    return {
        "data": {"doctors": [doctor_dict(doctor) for doctor in doctors]},
        "meta": {"request_id": str(uuid.uuid4())},
    }


@router.get("/doctors/{doctor_id}", tags=["Doctors"])
async def get_doctor(
    doctor_id: int,
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """Get details for a specific doctor."""
    del patient
    doctor = await SearchDoctors(uow).get_doctor_details(doctor_id)
    if doctor is None:
        raise DoctorNotFoundError("Doctor not found")
    locations = await SearchDoctors(uow).get_doctor_locations(doctor_id)
    return {
        "data": doctor_dict(
            doctor,
            location=", ".join(location.name for location in locations) or None,
        ),
        "meta": {"request_id": str(uuid.uuid4())},
    }


@router.get("/doctors/{doctor_id}/slots", tags=["Doctors"])
async def get_doctor_slots(
    doctor_id: int,
    patient: PatientContext = Depends(get_current_patient),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """Get available slots for a doctor."""
    del patient
    if date_from is None:
        date_from = datetime.now(tz=UTC)
    if date_from.tzinfo is None:
        date_from = date_from.replace(tzinfo=UTC)
    if date_to is None:
        date_to = date_from + timedelta(days=7)
    elif date_to.tzinfo is None:
        date_to = date_to.replace(tzinfo=UTC)

    slots = await CheckAvailability(uow).execute(
        doctor_id=doctor_id,
        date_from=date_from,
        date_to=date_to,
    )
    return {
        "data": {"slots": [slot_dict(slot) for slot in slots]},
        "meta": {"request_id": str(uuid.uuid4())},
    }
