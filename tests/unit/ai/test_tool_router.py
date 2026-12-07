"""Tool router rules: allowlist, schemas, and injected patient id."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.ai.tool_router import ToolContext, ToolRouter
from app.schemas.database import SlotStatus


def context() -> ToolContext:
    return ToolContext(patient_id=7, identity_subject="local|patient@example.com", idempotency_key=uuid4())


def router(uow: MagicMock) -> ToolRouter:
    return ToolRouter(uow, timeout_seconds=2)


@pytest.mark.asyncio
async def test_unknown_tool_is_rejected(mock_uow: MagicMock) -> None:
    result = await router(mock_uow).execute("drop_table", {}, context())
    assert result["ok"] is False
    assert result["code"] == "TOOL_NOT_ALLOWED"


@pytest.mark.asyncio
async def test_model_supplied_patient_id_is_rejected(mock_uow: MagicMock) -> None:
    result = await router(mock_uow).execute(
        "book_appointment",
        {"doctor_id": 1, "slot_id": 2, "confirmation": True, "patient_id": 99},
        context(),
    )
    assert result["ok"] is False
    assert result["code"] == "INVALID_ARGUMENTS"


@pytest.mark.asyncio
async def test_missing_specialty_is_rejected(mock_uow: MagicMock) -> None:
    result = await router(mock_uow).execute("search_doctors", {}, context())
    assert result["code"] == "INVALID_ARGUMENTS"


@pytest.mark.asyncio
async def test_unknown_location_does_not_search(mock_uow: MagicMock) -> None:
    mock_uow.locations.find_by_name = AsyncMock(return_value=None)
    mock_uow.doctors.find_by_specialty_and_location = AsyncMock()
    result = await router(mock_uow).execute(
        "search_doctors",
        {"specialty": "Cardiology", "location": "Missing Clinic", "consultation_mode": None},
        context(),
    )
    assert result["code"] == "LOCATION_NOT_FOUND"
    mock_uow.doctors.find_by_specialty_and_location.assert_not_called()


@pytest.mark.asyncio
async def test_confirmation_false_does_not_book(mock_uow: MagicMock) -> None:
    slot = MagicMock()
    slot.slot_id = 5
    slot.doctor_id = 3
    slot.start_at = MagicMock()
    slot.end_at = MagicMock()
    slot.start_at.isoformat.return_value = "2026-12-08T10:00:00+05:30"
    slot.end_at.isoformat.return_value = "2026-12-08T10:30:00+05:30"
    slot.mode = SlotStatus.AVAILABLE
    doctor = MagicMock()
    doctor.doctor_id = 3
    doctor.display_name = "Dr. Meera Iyer"
    doctor.specialty = "Cardiology"
    mock_uow.slots.find_by_id = AsyncMock(return_value=slot)
    mock_uow.doctors.find_by_id = AsyncMock(return_value=doctor)
    mock_uow.slots.reserve_slot = AsyncMock()

    result = await router(mock_uow).execute(
        "book_appointment",
        {"doctor_id": 3, "slot_id": 5, "confirmation": False},
        context(),
    )

    assert result["ok"] is False
    assert result["code"] == "CONFIRMATION_REQUIRED"
    mock_uow.slots.reserve_slot.assert_not_called()


@pytest.mark.asyncio
async def test_cancel_other_patient_is_not_found(mock_uow: MagicMock) -> None:
    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = None
    mock_uow.appointments.session.execute = AsyncMock(return_value=execute_result)

    result = await router(mock_uow).execute(
        "cancel_appointment",
        {"appointment_id": 4, "confirmation": True},
        context(),
    )

    assert result["code"] == "APPOINTMENT_NOT_FOUND"


def test_emergency_text_is_escalation() -> None:
    from app.ai.safety_guard import SafetyGuard

    message = SafetyGuard().emergency_message("I have chest pain and shortness of breath")
    assert message is not None
    assert "emergency" in message.lower()
