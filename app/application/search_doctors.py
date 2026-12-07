"""Use case for searching doctors."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.infrastructure.unit_of_work import UnitOfWork
    from app.schemas.database import ClinicLocation, Doctor


class SearchDoctors:
    """Use case for searching doctors by specialty and location."""

    def __init__(self, uow: UnitOfWork):
        self.uow = uow

    async def execute(
        self,
        specialty: str,
        location_id: int | None = None,
        consultation_mode: str | None = None,
        limit: int = 10,
    ) -> list[Doctor]:
        """Search for doctors by specialty, location, and consultation mode."""
        return await self.uow.doctors.find_by_specialty_and_location(
            specialty=specialty,
            location_id=location_id,
            consultation_mode=consultation_mode,
            limit=limit,
        )

    async def get_doctor_details(
        self,
        doctor_id: int,
    ) -> Doctor | None:
        """Get detailed information about a specific doctor."""
        return await self.uow.doctors.find_by_id(doctor_id)

    async def get_doctor_locations(
        self,
        doctor_id: int,
    ) -> list[ClinicLocation]:
        """Get locations where a doctor practices."""
        return await self.uow.locations.find_doctor_locations(doctor_id)
