"""Chat API endpoints."""

import uuid
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import PatientContext, get_current_patient
from app.application.chat_orchestrator import ChatOrchestrator
from app.exceptions import ValidationError

router = APIRouter()


class ConfirmedAction(BaseModel):
    """A button click that confirms a mutating tool."""

    model_config = ConfigDict(extra="forbid")

    tool: Literal["book_appointment", "cancel_appointment", "reschedule_appointment"]
    arguments: dict[str, Any]


class ChatRequest(BaseModel):
    """One patient message."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID | None = None
    confirmed_action: ConfirmedAction | None = None


def _idempotency_key(header: str | None) -> UUID | None:
    if not header:
        return None
    try:
        return UUID(header)
    except ValueError as exc:
        raise ValidationError("Idempotency-Key must be a UUID") from exc


@router.post("/chat", tags=["Chat"])
async def chat_message(
    body: ChatRequest,
    patient: PatientContext = Depends(get_current_patient),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    """Process a chat message and return the assistant response."""
    result = await ChatOrchestrator().handle(
        patient,
        body.content,
        conversation_id=body.conversation_id,
        confirmed_action=body.confirmed_action.model_dump() if body.confirmed_action else None,
        idempotency_key=_idempotency_key(idempotency_key),
    )
    return {"data": result, "meta": {"request_id": str(uuid.uuid4())}}
