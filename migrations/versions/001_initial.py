"""Initial schema.

Revision ID: 001_initial
Revises:
Create Date: 2026-12-07

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the doctor assistant tables."""
    op.create_table(
        "patients",
        sa.Column("patient_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("identity_subject", sa.String(255), nullable=False, unique=True),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("email", sa.String(320), unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("mobile", sa.String(32)),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('active','inactive','blocked')", name="ck_patients_status"),
    )
    op.create_table(
        "clinic_locations",
        sa.Column("location_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("address", sa.JSON(), server_default=sa.text("'{}'::json")),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "doctors",
        sa.Column("doctor_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("department", sa.String(120)),
        sa.Column("specialty", sa.String(120), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_doctors_specialty_active", "doctors", ["specialty", "active"])
    op.create_table(
        "doctor_location_modes",
        sa.Column("doctor_id", sa.BigInteger(), sa.ForeignKey("doctors.doctor_id"), primary_key=True),
        sa.Column(
            "location_id",
            sa.BigInteger(),
            sa.ForeignKey("clinic_locations.location_id"),
            primary_key=True,
        ),
        sa.Column("mode", sa.String(20), primary_key=True),
    )
    op.create_table(
        "doctor_slots",
        sa.Column("slot_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("doctor_id", sa.BigInteger(), sa.ForeignKey("doctors.doctor_id"), nullable=False),
        sa.Column("location_id", sa.BigInteger(), sa.ForeignKey("clinic_locations.location_id")),
        sa.Column("mode", sa.String(20), nullable=False, server_default="in_person"),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="available"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("end_at > start_at", name="ck_slots_valid_range"),
        sa.UniqueConstraint("doctor_id", "start_at", name="uq_slots_doctor_start"),
    )
    op.create_index(
        "ix_slots_doctor_start_status",
        "doctor_slots",
        ["doctor_id", "start_at", "status"],
    )
    op.create_table(
        "appointments",
        sa.Column("appointment_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("reference", sa.String(40), nullable=False, unique=True),
        sa.Column("patient_id", sa.BigInteger(), sa.ForeignKey("patients.patient_id"), nullable=False),
        sa.Column("doctor_id", sa.BigInteger(), sa.ForeignKey("doctors.doctor_id"), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), sa.ForeignKey("doctor_slots.slot_id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="confirmed"),
        sa.Column("idempotency_key", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.CHAR(64), nullable=False),
        sa.Column("reason_code", sa.String(40)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("patient_id", "idempotency_key", name="uq_appointment_idempotency"),
    )
    op.create_index("ix_appointments_patient_created", "appointments", ["patient_id", "created_at"])
    op.create_index("ix_appointments_doctor_status", "appointments", ["doctor_id", "status"])
    op.create_index(
        "uq_active_appointment_slot",
        "appointments",
        ["slot_id"],
        unique=True,
        postgresql_where=sa.text("status = 'confirmed'"),
    )
    op.create_table(
        "conversations",
        sa.Column("conversation_id", sa.Uuid(), primary_key=True),
        sa.Column("patient_id", sa.BigInteger(), sa.ForeignKey("patients.patient_id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("summary", sa.Text()),
        sa.Column("summary_updated_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('active','closed','expired')",
            name="ck_conversations_status",
        ),
    )
    op.create_table(
        "messages",
        sa.Column("message_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("conversations.conversation_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("provider_response_id", sa.String(255)),
        sa.Column("token_count", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_messages_conversation_created", "messages", ["conversation_id", "created_at"])
    op.create_table(
        "appointment_audit",
        sa.Column("audit_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "appointment_id",
            sa.BigInteger(),
            sa.ForeignKey("appointments.appointment_id"),
            nullable=False,
        ),
        sa.Column("actor_subject", sa.String(255), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("old_values", sa.JSON()),
        sa.Column("new_values", sa.JSON()),
        sa.Column("correlation_id", sa.Uuid()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "outbox_events",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("aggregate_type", sa.String(80), nullable=False),
        sa.Column("aggregate_id", sa.String(80), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_outbox_pending", "outbox_events", ["next_attempt_at"])


def downgrade() -> None:
    """Drop the doctor assistant tables."""
    op.drop_table("outbox_events")
    op.drop_table("appointment_audit")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.drop_table("appointments")
    op.drop_table("doctor_slots")
    op.drop_table("doctor_location_modes")
    op.drop_table("doctors")
    op.drop_table("clinic_locations")
    op.drop_table("patients")
