import uuid
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Reconciliation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Three-way matching result comparing PO, GRN, and Supplier Invoice."""

    __tablename__ = "reconciliations"

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("invoices.id", ondelete="CASCADE"), unique=True, index=True, nullable=False
    )
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("purchase_orders.id", ondelete="SET NULL"), index=True, nullable=True
    )
    goods_receipt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("goods_receipts.id", ondelete="SET NULL"), index=True, nullable=True
    )
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), default="low", index=True, nullable=False)
    risk_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    po_total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    invoice_total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    discrepancy_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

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

    reconciliation = relationship("Reconciliation", back_populates="discrepancies")
