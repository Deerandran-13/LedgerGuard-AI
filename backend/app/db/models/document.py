import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Uploaded source document (PO, GRN, or Supplier GST Invoice)."""

    __tablename__ = "documents"

    category: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    detected_mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    extraction_status: Mapped[str] = mapped_column(
        String(30), default="uploaded", index=True, nullable=False
    )
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=True
    )

    extraction = relationship(
        "DocumentExtraction",
        back_populates="document",
        uselist=False,
        cascade="all, delete-orphan",
    )


class DocumentExtraction(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured extraction, confidence, and validation record for an uploaded document."""

    __tablename__ = "document_extractions"

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    detected_category: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(30), default="pending", index=True, nullable=False
    )
    extraction_provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_identifier: Mapped[str | None] = mapped_column(String(100), nullable=True)
    processing_duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    extracted_data: Mapped[dict] = mapped_column(JSON_TYPE, nullable=False)
    original_extracted_data: Mapped[dict | None] = mapped_column(JSON_TYPE, nullable=True)
    uncertain_fields: Mapped[list] = mapped_column(JSON_TYPE, default=list, nullable=False)
    validation_errors: Mapped[list] = mapped_column(JSON_TYPE, default=list, nullable=False)
    corrected_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document = relationship("Document", back_populates="extraction")
