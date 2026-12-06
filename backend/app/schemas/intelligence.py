from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class DuplicateFindingOut(BaseModel):
    pair_key: str
    primary_document_id: UUID
    duplicate_document_id: UUID
    primary_filename: str
    duplicate_filename: str
    supplier_name: str | None = None
    supplier_gstin: str | None = None
    primary_invoice_number: str | None = None
    duplicate_invoice_number: str | None = None
    primary_total: Decimal
    duplicate_total: Decimal
    confidence_category: str  # EXACT_DUPLICATE_SIGNAL | HIGH_SIMILARITY | POSSIBLE_DUPLICATE
    signal_score: int
    signals: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    requires_human_review: bool = True
    detected_at: datetime


class ExposureItemOut(BaseModel):
    reconciliation_id: UUID
    supplier_name: str | None = None
    invoice_number: str | None = None
    category: str
    expected_amount: Decimal
    actual_amount: Decimal
    difference_amount: Decimal
    currency: str = "INR"
    exposure_bucket: str  # potential_exposure | human_confirmed | approved_correction | rejected_finding
    review_status: str
    source_references: dict = Field(default_factory=dict)
    explanation: str


class ExposureCategorySummary(BaseModel):
    category: str
    label: str
    finding_count: int
    total_exposure: Decimal


class FinancialExposureOut(BaseModel):
    currency: str = "INR"
    potential_exposure: Decimal
    human_confirmed_discrepancy: Decimal
    approved_correction_amount: Decimal
    rejected_finding_amount: Decimal
    total_supported_exposure: Decimal
    methodology_note: str
    by_category: list[ExposureCategorySummary] = Field(default_factory=list)
    items: list[ExposureItemOut] = Field(default_factory=list)


class PriorityItemOut(BaseModel):
    reconciliation_id: UUID
    invoice_number: str | None = None
    supplier_name: str | None = None
    priority_level: str  # CRITICAL | HIGH | MEDIUM | LOW
    priority_score: int
    discrepancy_amount: Decimal
    invoice_total_amount: Decimal
    outcome: str
    review_status: str
    reasons: list[str] = Field(default_factory=list)
    created_at: datetime
