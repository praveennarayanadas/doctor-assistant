"""Serialize domain rows for API and tool results."""

from __future__ import annotations

from typing import Any


def _value(item: Any) -> Any:
    return item.value if hasattr(item, "value") else item


def doctor_dict(
    doctor: Any,
    *,
    location: str | None = None,
    consultation_mode: str | None = None,
) -> dict[str, Any]:
    """Serialize a doctor."""
    return {
        "doctor_id": doctor.doctor_id,
        "display_name": doctor.display_name,
        "specialty": doctor.specialty,
        "department": doctor.department,
        "location": location,
        "consultation_mode": consultation_mode,
    }


def slot_dict(slot: Any) -> dict[str, Any]:
    """Serialize a doctor slot."""
    return {
        "slot_id": slot.slot_id,
        "doctor_id": slot.doctor_id,
        "location_id": slot.location_id,
        "start_at": slot.start_at.isoformat() if slot.start_at else None,
        "end_at": slot.end_at.isoformat() if slot.end_at else None,
        "status": _value(slot.status),
        "mode": _value(slot.mode),
    }


def appointment_dict(appointment: Any, slot: Any | None = None) -> dict[str, Any]:
    """Serialize an appointment, using the slot start as the scheduled time."""
    start_at = None
    if slot is not None and slot.start_at is not None:
        start_at = slot.start_at.isoformat()
    return {
        "appointment_id": appointment.appointment_id,
        "reference": appointment.reference,
        "patient_id": appointment.patient_id,
        "doctor_id": appointment.doctor_id,
        "slot_id": appointment.slot_id,
        "status": _value(appointment.status),
        "start_at": start_at,
        "cancelled_at": (
            appointment.cancelled_at.isoformat() if appointment.cancelled_at else None
        ),
    }
