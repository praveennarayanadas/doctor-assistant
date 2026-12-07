"""Use case for booking appointments."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy.exc import IntegrityError

from app.exceptions import (
    AppointmentNotFoundError,
    ConfirmationRequiredError,
    SlotNotFoundError,
    SlotUnavailableError,
    ValidationError,
)
from app.schemas.database import Appointment, AppointmentStatus, OutboxEvent

if TYPE_CHECKING:
    from app.infrastructure.unit_of_work import UnitOfWork


class BookAppointment:
    """Use case for booking appointments."""

    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        doctor_id: int,
        slot_id: int,
        patient_id: int,
        *,
        confirmation: bool,
        idempotency_key: uuid.UUID | None = None,
        actor_subject: str = "patient",
    ) -> Appointment:
        """Book an appointment inside the caller's transaction."""
        if not confirmation:
            raise ConfirmationRequiredError("Confirmation is required to book an appointment")

        patient = await self.uow.patients.find_by_id(patient_id)
        if patient is None or patient.status != "active":
            raise AppointmentNotFoundError("Patient not found")

        if idempotency_key is not None:
            existing = await self.uow.appointments.find_by_idempotency_key(
                patient_id,
                idempotency_key,
            )
            if existing is not None:
                return existing

        key = idempotency_key or uuid.uuid4()
        slot = await self.uow.slots.reserve_slot(slot_id)
        if slot is None:
            existing_slot = await self.uow.slots.find_by_id(slot_id)
            if existing_slot is None:
                raise SlotNotFoundError("Slot not found")
            raise SlotUnavailableError("Selected slot is no longer available")

        if slot.doctor_id != doctor_id:
            raise ValidationError(
                "The slot does not belong to the requested doctor",
                code="SLOT_DOCTOR_MISMATCH",
            )

        doctor = await self.uow.doctors.find_by_id(doctor_id)
        if doctor is None or not doctor.active:
            raise AppointmentNotFoundError("Doctor not found")

        appointment_ref = f"APT-{datetime.now(tz=UTC).year}-{uuid.uuid4().hex[:6].upper()}"
        request_hash = hashlib.sha256(
            f"{patient_id}:{doctor_id}:{slot_id}:{key}".encode()
        ).hexdigest()

        appointment = Appointment(
            doctor_id=doctor_id,
            slot_id=slot_id,
            patient_id=patient_id,
            reference=appointment_ref,
            status=AppointmentStatus.CONFIRMED,
            idempotency_key=key,
            request_hash=request_hash,
        )
        self.uow.appointments.session.add(appointment)
        try:
            await self.uow.appointments.session.flush()
        except IntegrityError as exc:
            raise SlotUnavailableError("Selected slot is no longer available") from exc

        await self.uow.audit.log_audit_event(
            appointment_id=appointment.appointment_id,
            actor_subject=actor_subject,
            action="booked",
            new_values={
                "reference": appointment.reference,
                "doctor_id": doctor_id,
                "slot_id": slot_id,
                "status": AppointmentStatus.CONFIRMED.value,
            },
        )
        self.uow.outbox.session.add(
            OutboxEvent(
                event_type="appointment_booked",
                aggregate_type="appointment",
                aggregate_id=str(appointment.appointment_id),
                payload={
                    "appointment_id": appointment.appointment_id,
                    "patient_id": appointment.patient_id,
                    "doctor_id": appointment.doctor_id,
                    "reference": appointment.reference,
                },
                published_at=None,
            )
        )
        return appointment
