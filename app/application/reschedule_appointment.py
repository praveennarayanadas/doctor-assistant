"""Use case for rescheduling appointments."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.exceptions import (
    AppointmentNotFoundError,
    ConfirmationRequiredError,
    SlotNotFoundError,
    SlotUnavailableError,
    ValidationError,
)
from app.schemas.database import Appointment, AppointmentStatus, DoctorSlot, OutboxEvent, SlotStatus

if TYPE_CHECKING:
    from app.infrastructure.unit_of_work import UnitOfWork


class RescheduleAppointment:
    """Use case for rescheduling appointments."""

    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        appointment_id: int,
        new_slot_id: int,
        patient_id: int,
        *,
        confirmation: bool,
        actor_subject: str = "patient",
    ) -> Appointment:
        """Move an appointment to a new slot in one transaction."""
        if not confirmation:
            raise ConfirmationRequiredError(
                "Confirmation is required to reschedule an appointment"
            )

        appointment = await self._get_and_validate_ownership(
            appointment_id=appointment_id,
            patient_id=patient_id,
        )

        if appointment.status != AppointmentStatus.CONFIRMED:
            raise ValidationError(
                "Only a confirmed appointment can be rescheduled",
                code="APPOINTMENT_NOT_ACTIVE",
            )

        if appointment.slot_id == new_slot_id:
            return appointment

        old_slot_id = appointment.slot_id
        new_slot = await self._lock_available_slot(new_slot_id)
        if new_slot.doctor_id != appointment.doctor_id:
            raise ValidationError(
                "The new slot must belong to the same doctor",
                code="SLOT_DOCTOR_MISMATCH",
            )

        old_slot = await self.uow.slots.find_by_id(old_slot_id)
        if old_slot is not None:
            old_slot.status = SlotStatus.AVAILABLE
        new_slot.status = SlotStatus.BOOKED
        appointment.slot_id = new_slot_id

        await self.uow.appointments.session.flush()
        await self.uow.audit.log_audit_event(
            appointment_id=appointment.appointment_id,
            actor_subject=actor_subject,
            action="rescheduled",
            old_values={"slot_id": old_slot_id},
            new_values={"slot_id": new_slot_id, "status": appointment.status.value},
        )
        self.uow.outbox.session.add(
            OutboxEvent(
                event_type="appointment_rescheduled",
                aggregate_type="appointment",
                aggregate_id=str(appointment.appointment_id),
                payload={
                    "appointment_id": appointment.appointment_id,
                    "patient_id": appointment.patient_id,
                    "doctor_id": appointment.doctor_id,
                    "old_slot_id": old_slot_id,
                    "new_slot_id": new_slot_id,
                },
                published_at=None,
            )
        )
        return appointment

    async def _get_and_validate_ownership(
        self,
        appointment_id: int,
        patient_id: int,
    ) -> Appointment:
        """Get appointment and verify patient ownership."""
        from sqlalchemy import select

        stmt = (
            select(Appointment)
            .where(
                Appointment.appointment_id == appointment_id,
                Appointment.patient_id == patient_id,
            )
            .with_for_update()
        )
        result = await self.uow.appointments.session.execute(stmt)
        appointment = result.scalar_one_or_none()
        if appointment is None:
            raise AppointmentNotFoundError("Appointment not found")
        return appointment

    async def _lock_available_slot(self, slot_id: int) -> DoctorSlot:
        """Lock a slot and require it to be available."""
        from sqlalchemy import select

        stmt = select(DoctorSlot).where(DoctorSlot.slot_id == slot_id).with_for_update()
        result = await self.uow.slots.session.execute(stmt)
        slot = result.scalar_one_or_none()
        if slot is None:
            raise SlotNotFoundError("Slot not found")
        if slot.status != SlotStatus.AVAILABLE:
            raise SlotUnavailableError("Selected slot is no longer available")
        return slot
