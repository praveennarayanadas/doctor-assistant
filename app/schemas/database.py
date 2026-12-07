"""SQLAlchemy database models - maps to PostgreSQL DDL from LLD."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CHAR,
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PgUUID  # noqa: N811
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
)


class UserRole(StrEnum):
    """User roles for RBAC."""

    PATIENT = "patient"
    RECEPTIONIST = "receptionist"
    ADMIN = "admin"


class SlotStatus(StrEnum):
    """Appointment slot status."""

    AVAILABLE = "available"
    BOOKED = "booked"
    BLOCKED = "blocked"


class AppointmentStatus(StrEnum):
    """Appointment status states."""

    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"


class ConsultationMode(StrEnum):
    """Consultation mode options."""

    IN_PERSON = "in_person"
    VIDEO = "video"


class MessageRole(StrEnum):
    """Message role in conversation."""

    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class Base(AsyncAttrs, DeclarativeBase):
    """Base declarative class with async support."""

    pass


def enum_values(enum_cls: type) -> list[str]:
    """Persist StrEnum values, not member names."""
    return [member.value for member in enum_cls]


def stored_enum(enum_cls: type, *, length: int = 20) -> Enum:
    """Store an enum as a varchar of its values."""
    return Enum(
        enum_cls,
        native_enum=False,
        length=length,
        values_callable=enum_values,
    )


# Association table for doctor-location-mode
doctor_location_modes = Table(
    "doctor_location_modes",
    Base.metadata,
    Column("doctor_id", BigInteger, ForeignKey("doctors.doctor_id"), primary_key=True),
    Column("location_id", BigInteger, ForeignKey("clinic_locations.location_id"), primary_key=True),
    Column("mode", stored_enum(ConsultationMode), primary_key=True),
)


class Patient(Base):
    """Patient model."""

    __tablename__ = "patients"

    patient_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    identity_subject: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    mobile: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("status IN ('active','inactive','blocked')", name="ck_patients_status"),
    )


class ClinicLocation(Base):
    """Clinic location model."""

    __tablename__ = "clinic_locations"

    location_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[dict[str, Any]] = mapped_column(JSON, server_default="{}::jsonb")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Doctor(Base):
    """Doctor model."""

    __tablename__ = "doctors"

    doctor_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    department: Mapped[str | None] = mapped_column(String(120))
    specialty: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_doctors_specialty_active", "specialty", "active"),)


class DoctorSlot(Base):
    """Doctor appointment slot model."""

    __tablename__ = "doctor_slots"

    slot_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    doctor_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("doctors.doctor_id"), nullable=False
    )
    location_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("clinic_locations.location_id")
    )
    mode: Mapped[ConsultationMode] = mapped_column(
        stored_enum(ConsultationMode), server_default="in_person", nullable=False
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[SlotStatus] = mapped_column(
        stored_enum(SlotStatus), server_default="available", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("end_at > start_at", name="ck_slots_valid_range"),
        UniqueConstraint("doctor_id", "start_at", name="uq_slots_doctor_start"),
        Index("ix_slots_doctor_start_status", "doctor_id", "start_at", "status"),
    )


class Appointment(Base):
    """Appointment model."""

    __tablename__ = "appointments"

    appointment_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    patient_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("patients.patient_id"), nullable=False
    )
    doctor_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("doctors.doctor_id"), nullable=False
    )
    slot_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("doctor_slots.slot_id"), nullable=False
    )
    status: Mapped[AppointmentStatus] = mapped_column(
        stored_enum(AppointmentStatus), server_default="confirmed", nullable=False
    )
    idempotency_key: Mapped[uuid.UUID] = mapped_column(PgUUID(as_uuid=True), nullable=False)
    request_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("patient_id", "idempotency_key", name="uq_appointment_idempotency"),
        Index("ix_appointments_patient_created", "patient_id", "created_at"),
        Index("ix_appointments_doctor_status", "doctor_id", "status"),
        Index(
            "uq_active_appointment_slot",
            "slot_id",
            unique=True,
            postgresql_where=text("status = 'confirmed'"),
        ),
    )


class Conversation(Base):
    """Conversation model for multi-turn chat."""

    __tablename__ = "conversations"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    patient_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("patients.patient_id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    summary: Mapped[str | None] = mapped_column(Text)
    summary_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        CheckConstraint("status IN ('active','closed','expired')", name="ck_conversations_status"),
    )


class Message(Base):
    """Message model for conversation history."""

    __tablename__ = "messages"

    message_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("conversations.conversation_id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[MessageRole] = mapped_column(stored_enum(MessageRole), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provider_response_id: Mapped[str | None] = mapped_column(String(255))
    token_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("ix_messages_conversation_created", "conversation_id", "created_at"),)


class AppointmentAudit(Base):
    """Audit log for appointment changes."""

    __tablename__ = "appointment_audit"

    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    appointment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("appointments.appointment_id"), nullable=False
    )
    actor_subject: Mapped[str] = mapped_column(String(255), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    old_values: Mapped[dict | None] = mapped_column(JSON)
    new_values: Mapped[dict | None] = mapped_column(JSON)
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(PgUUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class OutboxEvent(Base):
    """Transactional outbox for notifications."""

    __tablename__ = "outbox_events"

    event_id: Mapped[uuid.UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    aggregate_type: Mapped[str] = mapped_column(String(80), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(80), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    __table_args__ = (Index("ix_outbox_pending", "next_attempt_at", unique=False),)
