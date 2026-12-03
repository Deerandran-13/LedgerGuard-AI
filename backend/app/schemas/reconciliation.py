from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
    source_references: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ReconciliationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    invoice_id: UUID | None = None
    purchase_order_id: UUID | None = None
    goods_receipt_id: UUID | None = None
    po_document_id: UUID | None = None
    grn_document_id: UUID | None = None
    invoice_document_id: UUID | None = None
    status: str
    outcome: str = "NEEDS_REVIEW"
    risk_level: str
    risk_score: Decimal
    po_total_amount: Decimal
    invoice_total_amount: Decimal
    discrepancy_amount: Decimal
    summary: str | None = None
    line_item_matches: list[dict[str, Any]] = Field(default_factory=list)
    sie_provider: str | None = None
    sie_embed_model: str | None = None
    sie_rerank_model: str | None = None
    processing_duration_ms: int = 0
    reviewed_by: str | None = None
    review_decision: str | None = None
    review_notes: str | None = None
    reviewed_at: datetime | None = None
    risk_explanation: dict[str, Any] | None = None
    discrepancies: list[DiscrepancyOut] = []
    created_at: datetime
    updated_at: datetime


class ReconciliationRunRequest(BaseModel):
    invoice_id: UUID | None = None
    po_document_id: UUID | None = None
    grn_document_id: UUID | None = None
    invoice_document_id: UUID | None = None
    use_sie: bool = True
    price_tolerance_pct: Decimal = Decimal("1.00")
    qty_tolerance_pct: Decimal = Decimal("0.00")


class ReconciliationRunResponse(BaseModel):
    processed_count: int
    reconciliations: list[ReconciliationOut]


class ReconciliationReviewRequest(BaseModel):
    reviewer_name: str | None = Field(default=None, max_length=255)
    decision: Literal["approved", "rejected", "needs_more_info"]
    notes: str | None = None
