"""Repository for Doctor domain."""

from __future__ import annotations

from sqlalchemy import select

from app.repositories.base import BaseRepository
from app.schemas.database import Doctor


class DoctorRepository(BaseRepository):
    """Repository for Doctor operations."""

    model = Doctor

    async def find_by_specialty(self, specialty: str, active_only: bool = True) -> list[Doctor]:  # noqa: FBT002, FBT001
        """Find doctors by specialty."""
        stmt = select(Doctor).where(Doctor.specialty == specialty)
        if active_only:
            stmt = stmt.where(Doctor.active == True)  # noqa: E712
        stmt = stmt.order_by(Doctor.doctor_id)

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_active(self) -> list[Doctor]:
        """Find all active doctors."""
        stmt = select(Doctor).where(Doctor.active == True).order_by(Doctor.doctor_id)  # noqa: E712
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_by_id(self, doctor_id: int) -> Doctor | None:
        """Find a doctor by primary key."""
        stmt = select(Doctor).where(Doctor.doctor_id == doctor_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_specialty_and_location(
        self,
        specialty: str,
        location_id: int | None = None,
        consultation_mode: str | None = None,
        limit: int = 10,
    ) -> list[Doctor]:
        """Find active doctors by specialty, clinic, and consultation mode."""
        from app.schemas.database import doctor_location_modes

        stmt = select(Doctor).where(
            Doctor.specialty.ilike(specialty),
            Doctor.active.is_(True),
        )

        if location_id is not None or consultation_mode is not None:
            stmt = stmt.join(
                doctor_location_modes,
                Doctor.doctor_id == doctor_location_modes.c.doctor_id,
            )
            if location_id is not None:
                stmt = stmt.where(doctor_location_modes.c.location_id == location_id)
            if consultation_mode is not None:
                stmt = stmt.where(doctor_location_modes.c.mode == consultation_mode)

        stmt = stmt.distinct().order_by(Doctor.display_name).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
