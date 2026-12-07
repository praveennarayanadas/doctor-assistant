"""Use case for cancelling appointments."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from app.exceptions import AppointmentNotFoundError, ConfirmationRequiredError
from app.schemas.database import Appointment, AppointmentStatus, OutboxEvent, SlotStatus

if TYPE_CHECKING:
    from app.infrastructure.unit_of_work import UnitOfWork


class CancelAppointment:
    """Use case for cancelling appointments."""

    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        appointment_id: int,
        patient_id: int,
        *,
        confirmation: bool,
        reason_code: str | None = None,
        actor_subject: str = "patient",
    ) -> Appointment:
        """Cancel an appointment for a patient."""
        if not confirmation:
            raise ConfirmationRequiredError("Confirmation is required to cancel an appointment")

        appointment = await self._get_and_validate_ownership(
            appointment_id=appointment_id,
            patient_id=patient_id,
        )

        if appointment.status == AppointmentStatus.CANCELLED:
            return appointment

        previous_status = appointment.status.value
        appointment.status = AppointmentStatus.CANCELLED
        appointment.cancelled_at = datetime.now(tz=UTC)
        appointment.reason_code = reason_code

        slot = None
        if appointment.slot_id:
            slot = await self.uow.slots.find_by_id(appointment.slot_id)
            if slot:
                slot.status = SlotStatus.AVAILABLE

        self.uow.appointments.session.add(appointment)
        if slot:
            self.uow.slots.session.add(slot)

        await self.uow.appointments.session.flush()
        await self.uow.audit.log_audit_event(
            appointment_id=appointment.appointment_id,
            actor_subject=actor_subject,
            action="cancelled",
            old_values={"status": previous_status, "slot_id": appointment.slot_id},
            new_values={"status": AppointmentStatus.CANCELLED.value, "reason_code": reason_code},
        )

        await self._add_outbox_event(
            event_type="appointment_cancelled",
            appointment=appointment,
            reason_code=reason_code,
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

        if not appointment:
            raise AppointmentNotFoundError("Appointment not found")

        return appointment

    async def _add_outbox_event(
        self,
        event_type: str,
        appointment: Appointment,
        reason_code: str | None = None,
    ) -> None:
        """Add an outbox event for notification."""
        event = OutboxEvent(
            event_type=event_type,
            aggregate_type="appointment",
            aggregate_id=str(appointment.appointment_id),
            payload={
                "appointment_id": appointment.appointment_id,
                "patient_id": appointment.patient_id,
                "doctor_id": appointment.doctor_id,
                "reason_code": reason_code,
            },
            published_at=None,
        )
        self.uow.outbox.session.add(event)
