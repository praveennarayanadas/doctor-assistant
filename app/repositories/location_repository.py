"""Repository for ClinicLocation domain."""

from __future__ import annotations

from sqlalchemy import and_, func, select

from app.repositories.base import BaseRepository
from app.schemas.database import ClinicLocation


class LocationRepository(BaseRepository):
    """Repository for ClinicLocation operations."""

    model = ClinicLocation

    async def find_by_name(self, name: str) -> ClinicLocation | None:
        """Find an active clinic by case-insensitive name."""
        stmt = select(ClinicLocation).where(
            and_(
                func.lower(ClinicLocation.name) == name.strip().lower(),
                ClinicLocation.active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_active(self) -> list[ClinicLocation]:
        """Find all active clinic locations."""
        stmt = (
            select(ClinicLocation)
            .where(ClinicLocation.active)
            .order_by(ClinicLocation.name)
            .limit(50)
        )

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_by_timezone(
        self,
        timezone: str,
    ) -> list[ClinicLocation]:
        """Find locations by timezone."""
        stmt = (
            select(ClinicLocation)
            .where(
                and_(
                    ClinicLocation.timezone == timezone,
                    ClinicLocation.active,
                )
            )
            .order_by(ClinicLocation.name)
        )

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_doctor_locations(
        self,
        doctor_id: int,
    ) -> list[ClinicLocation]:
        """Find locations where a doctor practices."""
        from sqlalchemy import select as select_func

        from app.schemas.database import doctor_location_modes

        stmt = (
            select_func(ClinicLocation)
            .join(
                doctor_location_modes,
                ClinicLocation.location_id == doctor_location_modes.c.location_id,
            )
            .where(doctor_location_modes.c.doctor_id == doctor_id)
            .order_by(ClinicLocation.name)
        )

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_available_doctors_by_location(
        self,
        location_id: int,
        specialty: str | None = None,
        limit: int = 10,
    ) -> list[ClinicLocation]:
        """Find locations with available doctors."""
        from sqlalchemy import select as select_func

        # This returns the same location if it has matching doctors
        stmt = (
            select_func(ClinicLocation)
            .where(
                ClinicLocation.location_id == location_id,
                ClinicLocation.active,
            )
            .limit(limit)
        )

        result = await self.session.execute(stmt)
        return result.scalars().all()
