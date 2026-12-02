from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class DiscrepancyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reconciliation_id: UUID
    category: str
    severity: str
    field_name: str | None = None
    expected_value: str | None = None
    actual_value: str | None = None
    variance_amount: Decimal
    explanation: str
    created_at: datetime


class ReconciliationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_id: UUID
    purchase_order_id: UUID | None = None
    goods_receipt_id: UUID | None = None
    status: str
    risk_level: str
    risk_score: Decimal
    po_total_amount: Decimal
    invoice_total_amount: Decimal
    discrepancy_amount: Decimal
    summary: str | None = None
    discrepancies: list[DiscrepancyOut] = []
    created_at: datetime
    updated_at: datetime


class ReconciliationRunRequest(BaseModel):
    invoice_id: UUID | None = None


class ReconciliationRunResponse(BaseModel):
    processed_count: int
    reconciliations: list[ReconciliationOut]
