"""Allowlisted tool execution. The model never supplies patient_id."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

from pydantic import ValidationError as ModelValidationError

from app.ai.safety_guard import SafetyGuard
from app.ai.tool_schemas import (
    TOOL_MODELS,
    BookAppointmentArgs,
    CancelAppointmentArgs,
    CheckAvailabilityArgs,
    RecommendSpecialtyArgs,
    RescheduleAppointmentArgs,
    SearchDoctorsArgs,
    parse_datetime,
)
from app.application.book_appointment import BookAppointment
from app.application.cancel_appointment import CancelAppointment
from app.application.check_availability import CheckAvailability
from app.application.reschedule_appointment import RescheduleAppointment
from app.application.search_doctors import SearchDoctors
from app.exceptions import APIError
from app.presenters import appointment_dict, doctor_dict, slot_dict
from app.schemas.database import AppointmentStatus

logger = logging.getLogger(__name__)

MAX_AVAILABILITY_DAYS = 31
SPECIALTY_ALIASES = {
    "cardiology": "Cardiology",
    "cardiologist": "Cardiology",
    "heart": "Cardiology",
    "orthopedics": "Orthopedics",
    "orthopedic": "Orthopedics",
    "orthopedist": "Orthopedics",
    "orthopaedics": "Orthopedics",
    "general medicine": "General Medicine",
    "general": "General Medicine",
    "gp": "General Medicine",
    "physician": "General Medicine",
}
SYMPTOM_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("chest", "heart", "palpitation"), "Cardiology"),
    (("ankle", "knee", "bone", "joint", "swollen", "fracture", "sprain"), "Orthopedics"),
    (("skin", "rash", "itch"), "Dermatology"),
    (("child", "infant", "baby"), "Pediatrics"),
)
DISCLAIMER = "This is not a diagnosis or a treatment plan. A clinician needs to assess you."


@dataclass(frozen=True)
class ToolContext:
    """Identity and request metadata injected by the backend."""

    patient_id: int
    identity_subject: str
    idempotency_key: UUID | None = None


def tool_ok(code: str, data: dict[str, Any] | None = None, message: str = "") -> dict[str, Any]:
    """Successful tool payload."""
    return {"ok": True, "code": code, "message": message, "data": data or {}}


def tool_fail(code: str, message: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    """Structured tool failure. This is not a successful transaction."""
    return {"ok": False, "code": code, "message": message, "data": data or {}}


def canonical_specialty(value: str) -> str:
    """Map common specialty phrases onto seeded department names."""
    return SPECIALTY_ALIASES.get(value.strip().lower(), value.strip())


class ToolRouter:
    """Validate and execute one registered tool."""

    def __init__(self, uow: Any, *, timeout_seconds: float = 30):
        self.uow = uow
        self.timeout_seconds = timeout_seconds
        self.safety = SafetyGuard()

    async def execute(self, name: str, arguments: Any, ctx: ToolContext) -> dict[str, Any]:
        """Run one tool call, or return a structured error."""
        if name not in TOOL_MODELS:
            return tool_fail("TOOL_NOT_ALLOWED", f"{name} is not a registered tool")

        if not isinstance(arguments, dict):
            return tool_fail("INVALID_ARGUMENTS", "Tool arguments must be an object")

        try:
            self.safety.validate_tool_arguments(arguments)
            parsed = TOOL_MODELS[name].model_validate(arguments)
        except APIError as exc:
            return tool_fail(exc.code, exc.message)
        except ModelValidationError as exc:
            return tool_fail("INVALID_ARGUMENTS", "Tool arguments are invalid", {"errors": exc.errors()})

        try:
            return await asyncio.wait_for(self._dispatch(name, parsed, ctx), self.timeout_seconds)
        except TimeoutError:
            return tool_fail("TOOL_TIMEOUT", "The tool timed out")
        except APIError as exc:
            return tool_fail(exc.code, exc.message)
        except Exception:
            logger.exception("Tool %s failed", name)
            return tool_fail("TOOL_ERROR", "The tool could not complete")

    async def _dispatch(self, name: str, parsed: Any, ctx: ToolContext) -> dict[str, Any]:
        if name == "search_doctors":
            return await self._search(parsed, ctx)
        if name == "check_availability":
            return await self._availability(parsed)
        if name == "book_appointment":
            return await self._book(parsed, ctx)
        if name == "cancel_appointment":
            return await self._cancel(parsed, ctx)
        if name == "reschedule_appointment":
            return await self._reschedule(parsed, ctx)
        return await self._recommend(parsed)

    async def _search(self, args: SearchDoctorsArgs, ctx: ToolContext) -> dict[str, Any]:
        del ctx
        location_id = None
        location_name = None
        if args.location:
            location = await self.uow.locations.find_by_name(args.location)
            if location is None:
                return tool_fail("LOCATION_NOT_FOUND", f"No clinic named {args.location}")
            location_id = location.location_id
            location_name = location.name

        doctors = await SearchDoctors(self.uow).execute(
            specialty=canonical_specialty(args.specialty),
            location_id=location_id,
            consultation_mode=args.consultation_mode,
            limit=10,
        )
        return tool_ok(
            "OK",
            {
                "doctors": [
                    doctor_dict(
                        doctor,
                        location=location_name,
                        consultation_mode=args.consultation_mode,
                    )
                    for doctor in doctors
                ]
            },
        )

    async def _availability(self, args: CheckAvailabilityArgs) -> dict[str, Any]:
        doctor = await self.uow.doctors.find_by_id(args.doctor_id)
        if doctor is None or not doctor.active:
            return tool_fail("DOCTOR_NOT_FOUND", "Doctor not found")

        start = parse_datetime(args.date_from)
        end = parse_datetime(args.date_to)
        if end < start:
            return tool_fail("INVALID_ARGUMENTS", "date_to must be on or after date_from")
        if end - start > timedelta(days=MAX_AVAILABILITY_DAYS):
            return tool_fail("INVALID_ARGUMENTS", "The date window cannot exceed 31 days")

        slots = await CheckAvailability(self.uow).execute(args.doctor_id, start, end)
        return tool_ok(
            "OK",
            {
                "doctor_id": doctor.doctor_id,
                "doctor_name": doctor.display_name,
                "slots": [slot_dict(slot) for slot in slots],
            },
        )

    async def _book(self, args: BookAppointmentArgs, ctx: ToolContext) -> dict[str, Any]:
        slot = await self.uow.slots.find_by_id(args.slot_id)
        doctor = await self.uow.doctors.find_by_id(args.doctor_id)
        if slot is None or doctor is None or slot.doctor_id != doctor.doctor_id:
            return tool_fail("SLOT_NOT_FOUND", "That doctor and slot could not be verified")

        preview = {
            "doctor_id": doctor.doctor_id,
            "doctor_name": doctor.display_name,
            "specialty": doctor.specialty,
            "slot_id": slot.slot_id,
            "start_at": slot.start_at.isoformat(),
            "end_at": slot.end_at.isoformat(),
            "mode": slot.mode.value if hasattr(slot.mode, "value") else slot.mode,
        }
        if not args.confirmation:
            return tool_fail(
                "CONFIRMATION_REQUIRED",
                "Ask the patient to confirm this booking before it is created.",
                {
                    "preview": preview,
                    "confirmed_action": {
                        "tool": "book_appointment",
                        "arguments": {
                            "doctor_id": args.doctor_id,
                            "slot_id": args.slot_id,
                            "confirmation": True,
                        },
                    },
                },
            )

        appointment = await BookAppointment(self.uow).execute(
            doctor_id=args.doctor_id,
            slot_id=args.slot_id,
            patient_id=ctx.patient_id,
            confirmation=True,
            idempotency_key=ctx.idempotency_key,
            actor_subject=ctx.identity_subject,
        )
        booked_slot = await self.uow.slots.find_by_id(appointment.slot_id)
        data = appointment_dict(appointment, booked_slot)
        data["doctor_name"] = doctor.display_name
        code = "BOOKED" if appointment.status == AppointmentStatus.CONFIRMED else "OK"
        return tool_ok(code, data, f"Appointment {appointment.reference} is {data['status']}.")

    async def _cancel(self, args: CancelAppointmentArgs, ctx: ToolContext) -> dict[str, Any]:
        appointment = await self._owned_appointment(args.appointment_id, ctx.patient_id)
        if isinstance(appointment, dict):
            return appointment
        slot = await self.uow.slots.find_by_id(appointment.slot_id)
        preview = appointment_dict(appointment, slot)
        if not args.confirmation:
            return tool_fail(
                "CONFIRMATION_REQUIRED",
                "Ask the patient to confirm cancellation.",
                {
                    "preview": preview,
                    "confirmed_action": {
                        "tool": "cancel_appointment",
                        "arguments": {
                            "appointment_id": args.appointment_id,
                            "confirmation": True,
                        },
                    },
                },
            )

        cancelled = await CancelAppointment(self.uow).execute(
            appointment_id=args.appointment_id,
            patient_id=ctx.patient_id,
            confirmation=True,
            actor_subject=ctx.identity_subject,
        )
        data = appointment_dict(cancelled, slot)
        return tool_ok("CANCELLED", data, f"Appointment {cancelled.reference} is cancelled.")

    async def _reschedule(
        self,
        args: RescheduleAppointmentArgs,
        ctx: ToolContext,
    ) -> dict[str, Any]:
        appointment = await self._owned_appointment(args.appointment_id, ctx.patient_id)
        if isinstance(appointment, dict):
            return appointment
        new_slot = await self.uow.slots.find_by_id(args.new_slot_id)
        if new_slot is None:
            return tool_fail("SLOT_NOT_FOUND", "The new slot was not found")
        if new_slot.doctor_id != appointment.doctor_id:
            return tool_fail("SLOT_DOCTOR_MISMATCH", "The new slot must belong to the same doctor")

        current_slot = await self.uow.slots.find_by_id(appointment.slot_id)
        preview = {
            "appointment": appointment_dict(appointment, current_slot),
            "new_slot": slot_dict(new_slot),
        }
        if not args.confirmation:
            return tool_fail(
                "CONFIRMATION_REQUIRED",
                "Ask the patient to confirm the new time.",
                {
                    "preview": preview,
                    "confirmed_action": {
                        "tool": "reschedule_appointment",
                        "arguments": {
                            "appointment_id": args.appointment_id,
                            "new_slot_id": args.new_slot_id,
                            "confirmation": True,
                        },
                    },
                },
            )

        updated = await RescheduleAppointment(self.uow).execute(
            appointment_id=args.appointment_id,
            new_slot_id=args.new_slot_id,
            patient_id=ctx.patient_id,
            confirmation=True,
            actor_subject=ctx.identity_subject,
        )
        data = appointment_dict(updated, new_slot)
        return tool_ok("RESCHEDULED", data, f"Appointment {updated.reference} was rescheduled.")

    async def _recommend(self, args: RecommendSpecialtyArgs) -> dict[str, Any]:
        text = f"{args.symptom_description} {args.relevant_context or ''}"
        emergency = self.safety.emergency_message(text)
        if emergency:
            return tool_ok(
                "ESCALATED",
                {"specialty": None, "urgent": True, "disclaimer": DISCLAIMER},
                emergency,
            )

        lowered = text.lower()
        specialty = "General Medicine"
        for words, name in SYMPTOM_RULES:
            if any(word in lowered for word in words):
                specialty = name
                break
        return tool_ok(
            "OK",
            {
                "specialty": specialty,
                "urgent": False,
                "disclaimer": DISCLAIMER,
                "note": f"A {specialty.lower()} clinician is a reasonable next step.",
            },
            DISCLAIMER,
        )

    async def _owned_appointment(self, appointment_id: int, patient_id: int) -> Any:
        from sqlalchemy import select

        from app.schemas.database import Appointment

        stmt = select(Appointment).where(
            Appointment.appointment_id == appointment_id,
            Appointment.patient_id == patient_id,
        )
        result = await self.uow.appointments.session.execute(stmt)
        appointment = result.scalar_one_or_none()
        if appointment is None:
            return tool_fail("APPOINTMENT_NOT_FOUND", "Appointment not found")
        return appointment
