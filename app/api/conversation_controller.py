"""Conversation history endpoints."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from app.api.deps import PatientContext, get_current_patient, get_uow
from app.exceptions import NotFoundError
from app.infrastructure.unit_of_work import UnitOfWork
from app.schemas.database import Conversation

router = APIRouter()


def _conversation_dict(conversation: Conversation) -> dict:
    return {
        "conversation_id": str(conversation.conversation_id),
        "status": conversation.status,
        "created_at": conversation.created_at.isoformat() if conversation.created_at else None,
        "updated_at": conversation.updated_at.isoformat() if conversation.updated_at else None,
    }


@router.get("/conversations", tags=["Chat"])
async def list_conversations(
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """List conversations owned by the authenticated patient."""
    conversations = await uow.conversations.find_by_patient(patient.patient_id, limit=30)
    return {
        "data": {"conversations": [_conversation_dict(item) for item in conversations]},
        "meta": {"request_id": str(uuid.uuid4())},
    }


@router.post("/conversations", tags=["Chat"])
async def start_conversation(
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """Close the active conversation and start a new one."""
    active = await uow.conversations.find_active_by_patient(patient.patient_id)
    if active is not None:
        active.status = "closed"
        active.updated_at = datetime.now(tz=UTC)
    conversation = Conversation(
        conversation_id=uuid.uuid4(),
        patient_id=patient.patient_id,
        status="active",
    )
    uow.conversations.session.add(conversation)
    await uow.conversations.session.flush()
    return {
        "data": _conversation_dict(conversation),
        "meta": {"request_id": str(uuid.uuid4())},
    }


@router.get("/conversations/{conversation_id}/messages", tags=["Chat"])
async def list_messages(
    conversation_id: uuid.UUID,
    patient: PatientContext = Depends(get_current_patient),
    uow: UnitOfWork = Depends(get_uow),
) -> dict:
    """List messages in a conversation owned by the authenticated patient."""
    conversation = await uow.conversations.find_for_patient(conversation_id, patient.patient_id)
    if conversation is None:
        raise NotFoundError("Conversation not found")
    messages = await uow.messages.find_by_conversation(conversation_id, limit=200)
    return {
        "data": {
            "messages": [
                {
                    "message_id": str(message.message_id),
                    "role": message.role.value,
                    "content": message.content,
                    "created_at": message.created_at.isoformat() if message.created_at else None,
                }
                for message in messages
            ]
        },
        "meta": {"request_id": str(uuid.uuid4())},
    }
