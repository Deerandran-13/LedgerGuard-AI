import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


class Reconciliation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Three-way matching result comparing PO, GRN, and Supplier Invoice."""

    __tablename__ = "reconciliations"

    invoice_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), unique=True, index=True, nullable=True
    )
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_orders.id", ondelete="SET NULL"), index=True, nullable=True
    )
    goods_receipt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("goods_receipts.id", ondelete="SET NULL"), index=True, nullable=True
    )
    po_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), index=True, nullable=True
    )
    grn_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), index=True, nullable=True
    )
    invoice_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), index=True, nullable=True
    )
    organization_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=True
    )
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True, nullable=False)
    outcome: Mapped[str] = mapped_column(
        String(40), default="NEEDS_REVIEW", index=True, nullable=False
    )
    risk_level: Mapped[str] = mapped_column(String(20), default="low", index=True, nullable=False)
    risk_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    po_total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    invoice_total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    discrepancy_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    line_item_matches: Mapped[list] = mapped_column(JSON_TYPE, default=list, nullable=False)
    sie_provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sie_embed_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sie_rerank_model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    processing_duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    review_decision: Mapped[str | None] = mapped_column(String(30), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    risk_explanation: Mapped[dict | None] = mapped_column(JSON_TYPE, nullable=True)

    discrepancies = relationship(
        "Discrepancy", back_populates="reconciliation", cascade="all, delete-orphan"
    )
    approval = relationship("Approval", back_populates="reconciliation", uselist=False)


class Discrepancy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Individual mismatch or risk finding detected during reconciliation."""

    __tablename__ = "discrepancies"

    reconciliation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("reconciliations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    category: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="medium", index=True, nullable=False)
    field_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    expected_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    actual_value: Mapped[str | None] = mapped_column(String(255), nullable=True)
    variance_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    source_references: Mapped[dict] = mapped_column(JSON_TYPE, default=dict, nullable=False)

    reconciliation = relationship("Reconciliation", back_populates="discrepancies")
