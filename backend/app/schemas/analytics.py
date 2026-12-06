from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class OutcomeBucket(BaseModel):
    outcome: str
    count: int


class MonthlyMetric(BaseModel):
    month: str  # YYYY-MM
    invoice_value: Decimal
    review_value: Decimal
    discrepancy_value: Decimal


class DiscrepancyBucket(BaseModel):
    category: str
    label: str
    count: int


class ApprovalWorkflowCounts(BaseModel):
    pending: int
    approved: int
    rejected: int


class AnalyticsOverviewOut(BaseModel):
    total_invoice_value_processed: Decimal
    total_documents_processed: int
    total_reconciliations: int
    matched_transactions: int
    review_required_transactions: int
    potential_discrepancy_value: Decimal
    pending_approvals: int
    completed_approvals: int
    outcome_distribution: list[OutcomeBucket]
    monthly_processing: list[MonthlyMetric]
    discrepancy_distribution: list[DiscrepancyBucket]
    approval_workflow: ApprovalWorkflowCounts


class SupplierRiskIndicator(BaseModel):
    level: str  # INSUFFICIENT_DATA | LOW | ELEVATED | HIGH
    indicator_label: str = "INSUFFICIENT_DATA"
    minimum_evidence_note: str = "Minimum 2 reconciliations required before calculating discrepancy rate."
    observed_discrepancy_rate: Decimal | None = None
    formula: str
    factors: list[str] = Field(default_factory=list)


class SupplierMonthlyTrend(BaseModel):
    month: str
    reconciliations: int
    invoice_value: Decimal
    discrepancy_value: Decimal


class SupplierIntelligenceOut(BaseModel):
    supplier_key: str
    supplier_name: str
    gstin: str | None = None
    invoices_processed: int
    total_invoice_value: Decimal
    successful_reconciliations: int
    discrepancy_count: int
    repeated_discrepancy_categories: list[str] = Field(default_factory=list)
    pending_review_count: int
    historical_discrepancy_amount: Decimal
    last_activity_at: datetime | None = None
    risk_indicator: SupplierRiskIndicator


class SupplierTransactionItem(BaseModel):
    reconciliation_id: UUID
    invoice_number: str | None = None
    outcome: str
    risk_level: str
    invoice_total_amount: Decimal
    discrepancy_amount: Decimal
    review_decision: str | None = None
    created_at: datetime


class SupplierDetailOut(BaseModel):
    summary: SupplierIntelligenceOut
    outcome_distribution: list[OutcomeBucket]
    discrepancy_breakdown: dict[str, int]
    monthly_trend: list[SupplierMonthlyTrend] = Field(default_factory=list)
    transactions: list[SupplierTransactionItem]
    recent_audit_activity: list[dict]


class ApprovalQueueItemOut(BaseModel):
    id: UUID
    reconciliation_id: UUID
    decision: str
    notes: str | None = None
    decided_at: datetime | None = None
    created_at: datetime
    invoice_number: str | None = None
    supplier_name: str | None = None
    transaction_value: Decimal
    discrepancy_amount: Decimal
    outcome: str
    risk_level: str
    reviewed_by: str | None = None
