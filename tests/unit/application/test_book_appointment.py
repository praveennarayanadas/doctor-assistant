"""Unit tests for BookAppointment use case."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.application.book_appointment import BookAppointment
from app.exceptions import ConfirmationRequiredError, SlotUnavailableError
from app.schemas.database import AppointmentStatus, SlotStatus


def _patient() -> MagicMock:
    patient = MagicMock()
    patient.patient_id = 1
    patient.status = "active"
    patient.identity_subject = "local|patient@example.com"
    return patient


def _doctor() -> MagicMock:
    doctor = MagicMock()
    doctor.doctor_id = 1
    doctor.active = True
    return doctor


class TestBookAppointment:
    """Tests for BookAppointment use case."""

    @pytest.mark.asyncio
    async def test_execute_requires_confirmation(self, mock_uow) -> None:
        """Booking without confirmation does not reserve a slot."""
        use_case = BookAppointment(mock_uow)

        with pytest.raises(ConfirmationRequiredError):
            await use_case.execute(
                doctor_id=1,
                slot_id=1,
                patient_id=1,
                confirmation=False,
            )

        mock_uow.slots.reserve_slot.assert_not_called()

    @pytest.mark.asyncio
    async def test_execute_fails_for_unavailable_slot(self, mock_uow, booked_slot) -> None:
        """Booking fails when the slot cannot be reserved."""
        mock_uow.patients.find_by_id = AsyncMock(return_value=_patient())
        mock_uow.slots.reserve_slot = AsyncMock(return_value=None)
        mock_uow.slots.find_by_id = AsyncMock(return_value=booked_slot)

        use_case = BookAppointment(mock_uow)

        with pytest.raises(SlotUnavailableError):
            await use_case.execute(
                doctor_id=1,
                slot_id=1,
                patient_id=1,
                confirmation=True,
            )

    @pytest.mark.asyncio
    async def test_execute_success(self, mock_uow, available_slot) -> None:
        """A confirmed booking stores the authenticated patient's id."""
        available_slot.status = SlotStatus.BOOKED
        mock_uow.patients.find_by_id = AsyncMock(return_value=_patient())
        mock_uow.doctors.find_by_id = AsyncMock(return_value=_doctor())
        mock_uow.slots.reserve_slot = AsyncMock(return_value=available_slot)
        mock_uow.appointments.find_by_idempotency_key = AsyncMock(return_value=None)
        mock_uow.appointments.session.flush = AsyncMock()
        mock_uow.audit.log_audit_event = AsyncMock()

        use_case = BookAppointment(mock_uow)
        result = await use_case.execute(
            doctor_id=1,
            slot_id=1,
            patient_id=1,
            confirmation=True,
            idempotency_key=uuid4(),
        )

        assert result.doctor_id == 1
        assert result.slot_id == 1
        assert result.patient_id == 1
        assert result.status == AppointmentStatus.CONFIRMED
        mock_uow.audit.log_audit_event.assert_awaited()
