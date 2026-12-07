"""Prompt builder for conversational AI."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.schemas.database import Doctor, DoctorSlot, Message


class PromptBuilder:
    """Builds prompts for the AI assistant."""

    SYSTEM_PROMPT = """You are a clinic appointment assistant. Help patients find a doctor, check real
availability, and book, cancel, or reschedule appointments.

Rules:
- Call only the registered tools. Do not invent doctors, times, or booking references.
- Never claim a booking, cancellation, or reschedule succeeded unless the tool result has ok=true.
- If a tool returns ok=false, explain that result and do not describe it as completed.
- Do not book, cancel, or reschedule unless confirmation is true. If the patient has not confirmed,
  call the tool with confirmation=false and ask them to confirm the preview.
- Do not diagnose, prescribe, or name a disease. Symptom requests only navigate to a specialty.
- For urgent symptoms, tell the patient to seek emergency care.
- Describe the tool result. Do not add appointment references that are not in the tool result."""

    APPOINTMENT_CONFIRMATION_TEXT = (
        "Please confirm that you would like to proceed with booking this appointment."
    )
    CANCELLATION_CONFIRMATION_TEXT = (
        "Please confirm that you would like to cancel this appointment."
    )
    RESCHEDULE_CONFIRMATION_TEXT = (
        "Please confirm that you would like to reschedule this appointment to the new slot."
    )

    def build_conversation_prompt(
        self,
        messages: list[Message],
        patient_context: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Build a conversation prompt from message history."""
        prompt_messages = []

        prompt_messages.append(
            {
                "role": "system",
                "content": self.SYSTEM_PROMPT,
            }
        )

        for msg in messages[-20:]:
            prompt_messages.append(
                {
                    "role": msg.role.value,
                    "content": msg.content,
                }
            )

        if patient_context:
            intro = f"\n\nPatient context: {patient_context}"
            if prompt_messages:
                prompt_messages[0]["content"] += intro

        return prompt_messages

    def build_appointment_context(
        self,
        appointment: Any,
    ) -> str:
        """Build context string for an appointment."""
        start_at = getattr(appointment, "start_at", None)
        scheduled = start_at.isoformat() if start_at else "See slot"
        return f"""
Appointment details:
- Reference: {appointment.reference}
- Doctor ID: {appointment.doctor_id}
- Slot ID: {appointment.slot_id}
- Status: {appointment.status.value}
- Scheduled at: {scheduled}
"""

    def build_doctor_context(
        self,
        doctor: Doctor,
        locations: list | None = None,
    ) -> str:
        """Build context string for a doctor."""
        context = f"""
Doctor details:
- Name: {doctor.display_name}
- Specialty: {doctor.specialty}
- Department: {doctor.department or "Not listed"}
"""
        if locations:
            loc_names = [loc.name for loc in locations]
            context += f"- Locations: {', '.join(loc_names)}\n"

        return context

    def build_slot_context(
        self,
        slot: DoctorSlot,
    ) -> str:
        """Build context string for a time slot."""
        return f"""
Slot details:
- Slot ID: {slot.slot_id}
- Start: {slot.start_at.isoformat() if slot.start_at else "Unknown"}
- End: {slot.end_at.isoformat() if slot.end_at else "Unknown"}
- Mode: {slot.mode.value}
- Status: {slot.status.value}
"""
