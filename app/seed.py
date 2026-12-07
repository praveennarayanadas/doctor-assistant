"""Seed a local clinic, doctors, slots, and one patient."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.infrastructure.database import SessionLocal, close_engine
from app.schemas.database import (
    ClinicLocation,
    ConsultationMode,
    Doctor,
    DoctorSlot,
    Patient,
    SlotStatus,
    doctor_location_modes,
)
from app.security.passwords import hash_password

PATIENT_EMAIL = "patient@example.com"
PATIENT_PASSWORD = "patient-dev"
CLINIC_ZONE = timezone(timedelta(hours=5, minutes=30))


async def seed() -> None:
    """Insert demo data once."""
    async with SessionLocal() as session:
        existing = await session.scalar(select(Patient).where(Patient.email == PATIENT_EMAIL))
        if existing is not None:
            print(f"Seed already present for {PATIENT_EMAIL}")
            return

        clinic = ClinicLocation(
            name="City Care Hospital",
            address={"city": "Bengaluru", "line": "12 Residency Road"},
            timezone="Asia/Kolkata",
            active=True,
        )
        session.add(clinic)
        await session.flush()

        doctors = [
            Doctor(
                display_name="Dr. Meera Iyer",
                department="Cardiology",
                specialty="Cardiology",
                active=True,
            ),
            Doctor(
                display_name="Dr. Arjun Rao",
                department="Orthopedics",
                specialty="Orthopedics",
                active=True,
            ),
            Doctor(
                display_name="Dr. Leela Nair",
                department="General Medicine",
                specialty="General Medicine",
                active=True,
            ),
        ]
        session.add_all(doctors)
        await session.flush()

        for doctor in doctors:
            await session.execute(
                doctor_location_modes.insert().values(
                    doctor_id=doctor.doctor_id,
                    location_id=clinic.location_id,
                    mode=ConsultationMode.IN_PERSON.value,
                )
            )

        day = datetime.now(tz=CLINIC_ZONE).date() + timedelta(days=1)
        booked_days = 0
        while booked_days < 5:
            if day.weekday() < 5:
                for doctor in doctors:
                    for hour in (10, 11, 15):
                        start = datetime(
                            day.year,
                            day.month,
                            day.day,
                            hour,
                            tzinfo=CLINIC_ZONE,
                        )
                        session.add(
                            DoctorSlot(
                                doctor_id=doctor.doctor_id,
                                location_id=clinic.location_id,
                                mode=ConsultationMode.IN_PERSON,
                                start_at=start,
                                end_at=start + timedelta(minutes=30),
                                status=SlotStatus.AVAILABLE,
                            )
                        )
                booked_days += 1
            day += timedelta(days=1)

        session.add(
            Patient(
                identity_subject=f"local|{PATIENT_EMAIL}",
                full_name="Priya Shah",
                email=PATIENT_EMAIL,
                password_hash=hash_password(PATIENT_PASSWORD),
                mobile="9876543210",
                status="active",
            )
        )
        await session.commit()
        print(f"Seeded clinic, doctors, slots, and {PATIENT_EMAIL} / {PATIENT_PASSWORD}")


async def main() -> None:
    """Run the seed and close the engine."""
    try:
        await seed()
    finally:
        await close_engine()


if __name__ == "__main__":
    asyncio.run(main())
