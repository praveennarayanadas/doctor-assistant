"""Repository for Conversation and Message domains."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import and_, select

from app.repositories.base import BaseRepository
from app.schemas.database import Conversation, Message, MessageRole

if TYPE_CHECKING:
    import uuid


class ConversationRepository(BaseRepository):
    """Repository for Conversation operations."""

    model = Conversation

    async def find_by_patient(
        self,
        patient_id: int,
        limit: int = 10,
    ) -> list[Conversation]:
        """Find conversations for a patient."""
        stmt = (
            select(Conversation)
            .where(Conversation.patient_id == patient_id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )

        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def find_active_by_patient(self, patient_id: int) -> Conversation | None:
        """Find active conversation for a patient."""
        stmt = (
            select(Conversation)
            .where(
                and_(
                    Conversation.patient_id == patient_id,
                    Conversation.status == "active",
                )
            )
            .order_by(Conversation.updated_at.desc())
            .limit(1)
        )

        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def find_for_patient(
        self,
        conversation_id: uuid.UUID,
        patient_id: int,
    ) -> Conversation | None:
        """Find a conversation owned by the patient."""
        stmt = select(Conversation).where(
            and_(
                Conversation.conversation_id == conversation_id,
                Conversation.patient_id == patient_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def close_conversation(self, conversation_id: uuid.UUID) -> Conversation | None:
        """Close an active conversation."""
        stmt = select(Conversation).where(
            and_(
                Conversation.conversation_id == conversation_id,
                Conversation.status == "active",
            )
        )

        result = await self.session.execute(stmt)
        conversation = result.scalar_one_or_none()

        if conversation:
            conversation.status = "closed"
            conversation.updated_at = datetime.now(tz=UTC)
            await self.session.flush()

        return conversation


class MessageRepository(BaseRepository):
    """Repository for Message operations."""

    model = Message

    async def find_by_conversation(
        self,
        conversation_id: uuid.UUID,
        limit: int = 100,
    ) -> list[Message]:
        """Find messages for a conversation, ordered by creation."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
            .limit(limit)
        )

        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def find_recent(
        self,
        conversation_id: uuid.UUID,
        limit: int = 10,
    ) -> list[Message]:
        """Return the newest messages, oldest first."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(reversed(result.scalars().all()))

    async def add_message(
        self,
        conversation_id: uuid.UUID,
        role: MessageRole,
        content: str,
        provider_response_id: str | None = None,
        token_count: int | None = None,
    ) -> Message:
        """Add a message to a conversation."""
        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            provider_response_id=provider_response_id,
            token_count=token_count,
        )
        self.session.add(message)
        await self.session.flush()
        return message

    async def get_last_user_message(self, conversation_id: uuid.UUID) -> Message | None:
        """Get the most recent user message in a conversation."""
        stmt = (
            select(Message)
            .where(
                and_(
                    Message.conversation_id == conversation_id,
                    Message.role == MessageRole.USER,
                )
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        )

        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def count_messages(self, conversation_id: uuid.UUID) -> int:
        """Count messages in a conversation."""
        from sqlalchemy import func

        stmt = select(func.count(Message.message_id)).where(
            Message.conversation_id == conversation_id
        )

        result = await self.session.execute(stmt)
        return result.scalar_one() or 0
