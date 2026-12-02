from dataclasses import dataclass, field
from decimal import Decimal

from app.db.models import GoodsReceipt, Invoice, PurchaseOrder

ZERO = Decimal("0.00")


@dataclass
class DiscrepancyFinding:
    category: str
    severity: str
    field_name: str
    expected_value: str
    actual_value: str
    variance_amount: Decimal
    explanation: str


@dataclass
class MatchResult:
    status: str
    risk_level: str
    risk_score: Decimal
    po_total_amount: Decimal
    invoice_total_amount: Decimal
    discrepancy_amount: Decimal
    summary: str
    findings: list[DiscrepancyFinding] = field(default_factory=list)


def evaluate_three_way_match(
    invoice: Invoice,
    purchase_order: PurchaseOrder | None,
    goods_receipt: GoodsReceipt | None,
    duplicate_count: int = 0,
) -> MatchResult:
    """Perform deterministic three-way matching using exact Decimal arithmetic."""
    findings: list[DiscrepancyFinding] = []
    risk_score = Decimal("0.00")

    invoice_total = Decimal(invoice.total_amount).quantize(Decimal("0.01"))
    po_total = (
        Decimal(purchase_order.total_amount).quantize(Decimal("0.01"))
        if purchase_order is not None
        else ZERO
    )

    if duplicate_count > 0:
        risk_score += Decimal("50.00")
        findings.append(
            DiscrepancyFinding(
                category="duplicate_invoice",
                severity="critical",
                field_name="invoice_number",
                expected_value="Unique invoice per supplier",
                actual_value=invoice.invoice_number,
                variance_amount=invoice_total,
                explanation=f"Potential duplicate invoice detected ({duplicate_count} matching record(s)).",
            )
        )

    if purchase_order is None:
        risk_score += Decimal("35.00")
        findings.append(
            DiscrepancyFinding(
                category="missing_po",
                severity="high",
                field_name="purchase_order_id",
                expected_value="Linked Purchase Order",
                actual_value="None",
                variance_amount=invoice_total,
                explanation="Supplier invoice has no linked Purchase Order for price verification.",
            )
        )
    else:
        amount_diff = (invoice_total - po_total).quantize(Decimal("0.01"))
        if amount_diff != ZERO:
            abs_diff = abs(amount_diff)
            severity = "high" if abs_diff > Decimal("1000.00") else "medium"
            risk_score += Decimal("30.00") if severity == "high" else Decimal("15.00")
            findings.append(
                DiscrepancyFinding(
                    category="amount_mismatch",
                    severity=severity,
                    field_name="total_amount",
                    expected_value=str(po_total),
                    actual_value=str(invoice_total),
                    variance_amount=abs_diff,
                    explanation=(
                        f"Invoice total ({invoice_total}) differs from PO total ({po_total}) "
                        f"by {abs_diff}."
                    ),
                )
            )

    if goods_receipt is None:
        risk_score += Decimal("25.00")
        findings.append(
            DiscrepancyFinding(
                category="missing_grn",
                severity="high",
                field_name="goods_receipt_id",
                expected_value="Linked Goods Receipt Note",
                actual_value="None",
                variance_amount=ZERO,
                explanation="No Goods Receipt Note (GRN) found to confirm physical delivery.",
            )
        )

    discrepancy_amount = abs(invoice_total - po_total).quantize(Decimal("0.01")) if purchase_order else invoice_total
    capped_score = min(risk_score, Decimal("100.00")).quantize(Decimal("0.01"))

    if capped_score >= Decimal("60.00"):
        risk_level = "critical"
    elif capped_score >= Decimal("35.00"):
        risk_level = "high"
    elif capped_score >= Decimal("15.00"):
        risk_level = "medium"
    else:
        risk_level = "low"

    status = "matched" if not findings else "flagged"
    summary = (
        "Three-way match passed with no discrepancies."
        if not findings
        else f"Flagged with {len(findings)} discrepancy finding(s); human review required."
    )

    return MatchResult(
        status=status,
        risk_level=risk_level,
        risk_score=capped_score,
        po_total_amount=po_total,
        invoice_total_amount=invoice_total,
        discrepancy_amount=discrepancy_amount,
        summary=summary,
        findings=findings,
    )
