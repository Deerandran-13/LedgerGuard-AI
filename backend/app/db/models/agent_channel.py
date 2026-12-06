import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, Numeric, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


class AgentConversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Multi-channel agent conversation tracking intake, language, and state."""

    __tablename__ = "agent_conversations"

    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=True
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    channel: Mapped[str] = mapped_column(String(30), default="web_text", index=True, nullable=False)
    external_contact_id: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="open", index=True, nullable=False)
    linked_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    linked_reconciliation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("reconciliations.id", ondelete="SET NULL"), index=True, nullable=True
    )
    normalized_payload: Mapped[dict] = mapped_column(JSON_TYPE, default=dict, nullable=False)
    last_guard_decision: Mapped[dict | None] = mapped_column(JSON_TYPE, nullable=True)

    messages = relationship(
        "AgentMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AgentMessage.created_at.asc()",
    )
    clarifications = relationship(
        "PendingClarification",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="PendingClarification.created_at.asc()",
    )


class AgentMessage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual inbound/outbound message or voice/document intake turn."""

    __tablename__ = "agent_messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agent_conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    direction: Mapped[str] = mapped_column(String(20), nullable=False)  # inbound | outbound
    channel: Mapped[str] = mapped_column(String(30), nullable=False)
    input_format: Mapped[str] = mapped_column(String(20), nullable=False)  # text | voice | document
    language: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    transcription_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    media_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    media_mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    media_storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    guard_passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    guard_details: Mapped[dict | None] = mapped_column(JSON_TYPE, nullable=True)

    conversation = relationship("AgentConversation", back_populates="messages")


class PendingClarification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Explicit clarification prompt when input is missing or uncertain."""

    __tablename__ = "pending_clarifications"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("agent_conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=True
    )
    field_name: Mapped[str] = mapped_column(String(100), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    question_en: Mapped[str] = mapped_column(Text, nullable=False)
    question_ta: Mapped[str] = mapped_column(Text, nullable=False)
    question_sent: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True, nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    validated_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    answered_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    conversation = relationship("AgentConversation", back_populates="clarifications")
