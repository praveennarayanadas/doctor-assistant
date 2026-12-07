"""Appointment query use cases."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.infrastructure.unit_of_work import UnitOfWork
    from app.schemas.database import Appointment


class GetPatientAppointments:
    """Query use case for getting patient appointments."""

    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        patient_id: int,
        limit: int = 10,
    ) -> list[Appointment]:
        """Get appointments for a patient."""
        return await self.uow.appointments.find_by_patient(patient_id, limit=limit)


class GetPatientUpcomingAppointments:
    """Query use case for getting patient's upcoming appointments."""

    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        patient_id: int,
        limit: int = 10,
    ) -> list[Appointment]:
        """Get the patient's most recent appointments."""
        return await self.uow.appointments.find_by_patient(patient_id, limit=limit)
