"""Repository for Patient domain."""

from __future__ import annotations

from sqlalchemy import and_, func, select

from app.repositories.base import BaseRepository
from app.schemas.database import Patient


class PatientRepository(BaseRepository):
    """Repository for Patient operations."""

    model = Patient

    async def find_by_email(self, email: str) -> Patient | None:
        """Find a patient by email address."""
        stmt = select(Patient).where(func.lower(Patient.email) == email.strip().lower())
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_identity_subject(self, subject: str) -> Patient | None:
        """Find patient by OAuth identity subject."""
        stmt = select(Patient).where(Patient.identity_subject == subject)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_active(self) -> list[Patient]:
        """Find all active patients."""
        stmt = select(Patient).where(Patient.status == "active").order_by(Patient.full_name)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def authenticate(
        self,
        identity_subject: str,
    ) -> Patient | None:
        """Find patient for authentication."""
        stmt = select(Patient).where(
            and_(
                Patient.identity_subject == identity_subject,
                Patient.status == "active",
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def find_by_id(self, patient_id: int) -> Patient | None:
        """Find patient by ID."""
        stmt = select(Patient).where(Patient.patient_id == patient_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_appointment_count(self, patient_id: int) -> int:
        """Get total appointment count for a patient."""
        from app.schemas.database import Appointment

        stmt = select(func.count(Appointment.appointment_id)).where(
            Appointment.patient_id == patient_id
        )

        result = await self.session.execute(stmt)
        return result.scalar_one() or 0
