from dataclasses import dataclass

from app.ai.sie_client import get_sie_client

VALID_DOC_TYPES = (
    "SUPPLIER_INVOICE",
    "PURCHASE_ORDER",
    "GOODS_RECEIPT_NOTE",
    "UNKNOWN",
)

KEYWORDS: dict[str, tuple[str, ...]] = {
    "SUPPLIER_INVOICE": (
        "tax invoice",
        "gst invoice",
        "invoice no",
        "invoice number",
        "cgst",
        "sgst",
        "igst",
        "gstin",
        "irn",
    ),
    "PURCHASE_ORDER": (
        "purchase order",
        "po number",
        "po no",
        "order date",
        "ship to",
        "vendor code",
    ),
    "GOODS_RECEIPT_NOTE": (
        "goods receipt",
        "grn",
        "receipt note",
        "received quantity",
        "accepted quantity",
        "delivery challan",
    ),
}


@dataclass
class ClassificationResult:
    document_type: str
    confidence: float | None
    provider: str


def classify_document_text(text: str, hint_category: str = "UNKNOWN") -> ClassificationResult:
    """Classify document text into SUPPLIER_INVOICE, PURCHASE_ORDER, GOODS_RECEIPT_NOTE, or UNKNOWN."""
    lowered = text.lower()
    scores: dict[str, int] = {doc_type: 0 for doc_type in KEYWORDS}
    for doc_type, terms in KEYWORDS.items():
        for term in terms:
            if term in lowered:
                scores[doc_type] += 1

    best_type = max(scores, key=lambda k: scores[k])
    best_score = scores[best_type]

    if best_score > 0:
        client = get_sie_client()
        return ClassificationResult(
            document_type=best_type,
            confidence=round(min(0.95, 0.45 + 0.1 * best_score), 4),
            provider="MOCK_SIE_HEURISTIC" if client.is_mock else "SIE",
        )

    if hint_category in VALID_DOC_TYPES and hint_category != "UNKNOWN":
        return ClassificationResult(
            document_type=hint_category,
            confidence=None,
            provider="USER_HINT",
        )

    return ClassificationResult(
        document_type="UNKNOWN",
        confidence=None,
        provider="UNCLASSIFIED",
    )
