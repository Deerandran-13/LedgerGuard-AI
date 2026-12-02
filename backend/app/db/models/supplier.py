from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Supplier(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Indian MSME vendor/supplier master record."""

    __tablename__ = "suppliers"

    name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    gstin: Mapped[str] = mapped_column(String(15), unique=True, index=True, nullable=False)
    pan: Mapped[str | None] = mapped_column(String(10), index=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    purchase_orders = relationship("PurchaseOrder", back_populates="supplier")
    goods_receipts = relationship("GoodsReceipt", back_populates="supplier")
    invoices = relationship("Invoice", back_populates="supplier")
