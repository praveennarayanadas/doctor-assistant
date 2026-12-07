"""Strict argument models for the six registered tools."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ConsultationModeName = Literal["in_person", "video"]


def parse_datetime(value: str) -> datetime:
    """Parse an ISO date or datetime and assume UTC when no zone is present."""
    text = value.strip()
    if len(text) == 10:
        parsed = datetime.fromisoformat(text)
    else:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


class ToolArgs(BaseModel):
    """Base model that rejects undeclared fields, including patient_id."""

    model_config = ConfigDict(extra="forbid")


class SearchDoctorsArgs(ToolArgs):
    """Arguments for search_doctors."""

    specialty: str = Field(min_length=1, max_length=120)
    location: str | None = None
    consultation_mode: ConsultationModeName | None = None

    @field_validator("location")
    @classmethod
    def blank_location(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()


class CheckAvailabilityArgs(ToolArgs):
    """Arguments for check_availability."""

    doctor_id: int = Field(gt=0)
    date_from: str
    date_to: str

    @field_validator("date_from", "date_to")
    @classmethod
    def valid_date(cls, value: str) -> str:
        parse_datetime(value)
        return value.strip()


class BookAppointmentArgs(ToolArgs):
    """Arguments for book_appointment. patient_id is not accepted."""

    doctor_id: int = Field(gt=0)
    slot_id: int = Field(gt=0)
    confirmation: bool


class CancelAppointmentArgs(ToolArgs):
    """Arguments for cancel_appointment."""

    appointment_id: int = Field(gt=0)
    confirmation: bool


class RescheduleAppointmentArgs(ToolArgs):
    """Arguments for reschedule_appointment."""

    appointment_id: int = Field(gt=0)
    new_slot_id: int = Field(gt=0)
    confirmation: bool


class RecommendSpecialtyArgs(ToolArgs):
    """Arguments for recommend_specialty."""

    symptom_description: str = Field(min_length=1, max_length=2000)
    relevant_context: str | None = Field(default=None, max_length=2000)


TOOL_MODELS: dict[str, type[ToolArgs]] = {
    "search_doctors": SearchDoctorsArgs,
    "check_availability": CheckAvailabilityArgs,
    "book_appointment": BookAppointmentArgs,
    "cancel_appointment": CancelAppointmentArgs,
    "reschedule_appointment": RescheduleAppointmentArgs,
    "recommend_specialty": RecommendSpecialtyArgs,
}


def openai_tools() -> list[dict]:
    """Tool definitions sent to the Responses API."""
    return [
        {
            "type": "function",
            "name": "search_doctors",
            "description": "Find active doctors by specialty. Location is a clinic name, not an id.",
            "strict": True,
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "specialty": {"type": "string"},
                    "location": {"type": ["string", "null"]},
                    "consultation_mode": {
                        "type": ["string", "null"],
                        "enum": ["in_person", "video", None],
                    },
                },
                "required": ["specialty", "location", "consultation_mode"],
            },
        },
        {
            "type": "function",
            "name": "check_availability",
            "description": "List available slots for a doctor between two dates. Dates come from the user, not from memory.",
            "strict": True,
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "doctor_id": {"type": "integer"},
                    "date_from": {"type": "string", "description": "ISO date or datetime"},
                    "date_to": {"type": "string", "description": "ISO date or datetime"},
                },
                "required": ["doctor_id", "date_from", "date_to"],
            },
        },
        {
            "type": "function",
            "name": "book_appointment",
            "description": "Book a slot only when confirmation is true. When confirmation is false, return a preview and do not book.",
            "strict": True,
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "doctor_id": {"type": "integer"},
                    "slot_id": {"type": "integer"},
                    "confirmation": {"type": "boolean"},
                },
                "required": ["doctor_id", "slot_id", "confirmation"],
            },
        },
        {
            "type": "function",
            "name": "cancel_appointment",
            "description": "Cancel the authenticated patient's appointment only when confirmation is true.",
            "strict": True,
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "appointment_id": {"type": "integer"},
                    "confirmation": {"type": "boolean"},
                },
                "required": ["appointment_id", "confirmation"],
            },
        },
        {
            "type": "function",
            "name": "reschedule_appointment",
            "description": "Move the authenticated patient's appointment to a new slot only when confirmation is true.",
            "strict": True,
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "appointment_id": {"type": "integer"},
                    "new_slot_id": {"type": "integer"},
                    "confirmation": {"type": "boolean"},
                },
                "required": ["appointment_id", "new_slot_id", "confirmation"],
            },
        },
        {
            "type": "function",
            "name": "recommend_specialty",
            "description": "Suggest a specialty to consult. This is navigation, not a diagnosis.",
            "strict": True,
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "symptom_description": {"type": "string"},
                    "relevant_context": {"type": ["string", "null"]},
                },
                "required": ["symptom_description", "relevant_context"],
            },
        },
    ]
