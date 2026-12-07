"""Shared test fixtures."""

from __future__ import annotations

import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://app:postgres_dev_password@localhost:5432/doctor_assistant",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("OPENAI_API_KEY", "test-key")
os.environ.setdefault("JWT_SECRET", "test-secret-value-ok")
os.environ.setdefault("JWT_ISSUER", "doctor-assistant-local")
os.environ.setdefault("JWT_AUDIENCE", "doctor-assistant-api")

import sys
from datetime import datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def mock_uow():
    """Create a mock UnitOfWork for testing."""
    uow = MagicMock()
    uow.slots = MagicMock()
    uow.appointments = MagicMock()
    uow.outbox = MagicMock()
    uow.patients = MagicMock()
    uow.doctors = MagicMock()
    uow.locations = MagicMock()
    uow.messages = MagicMock()

    uow.slots.session = MagicMock()
    uow.appointments.session = MagicMock()
    uow.outbox.session = MagicMock()
    uow.patients.session = MagicMock()
    uow.doctors.session = MagicMock()
    uow.locations.session = MagicMock()
    uow.messages.session = MagicMock()

    async def mock_commit():
        pass

    uow.commit = AsyncMock(side_effect=mock_commit)
    return uow


@pytest.fixture
def available_slot():
    """Create an available slot mock."""
    mock = MagicMock()
    mock.slot_id = 1
    mock.status = "available"
    mock.start_at = datetime(2026, 12, 15, 10, 0)
    mock.doctor_id = 1
    mock.consultation_mode = "in_person"
    mock.location_id = 1
    return mock


@pytest.fixture
def booked_slot():
    """Create a booked slot mock."""
    mock = MagicMock()
    mock.slot_id = 2
    mock.status = "booked"
    return mock


@pytest.fixture
def sample_doctor():
    """Create a sample doctor mock."""
    mock = MagicMock()
    mock.doctor_id = 1
    mock.specialty = "Cardiology"
    mock.active = True
    mock.display_name = "Dr. Smith"
    return mock


@pytest.fixture
def sample_appointment():
    """Create a sample appointment mock."""
    mock = MagicMock()
    mock.appointment_id = 1
    mock.doctor_id = 1
    mock.slot_id = 1
    mock.patient_id = 1
    mock.status = "confirmed"
    mock.reference = "APT-2026-ABC123"
    return mock