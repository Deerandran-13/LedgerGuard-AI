"""Tamil & English language detection, normalized extraction, and localization.

Preserves all financial numbers, GSTINs, invoice numbers, dates, quantities,
and monetary values verbatim without silent translation or alteration.
"""

from decimal import Decimal, InvalidOperation
import re
from typing import Literal

from app.schemas.agent_channel import NormalizedBusinessPayload, NormalizedLineItem

TAMIL_RANGE_RE = re.compile(r"[\u0B80-\u0BFF]")
GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
INV_RE = re.compile(
    r"(?:invoice\s*(?:no|number|#)?|inv|ரசீது\s*(?:எண்)?|பில்\s*(?:எண்)?)\s*[:\-#]?\s*([A-Z0-9][A-Z0-9/\-]{2,})",
    re.IGNORECASE,
)
PO_RE = re.compile(
    r"(?:(?:purchase\s*order|po)\s*(?:no|number|#)?|கொள்முதல்\s*ஆணை)\s*[:\-#]?\s*([A-Z0-9][A-Z0-9/\-]{2,})",
    re.IGNORECASE,
)
GRN_RE = re.compile(
    r"(?:grn\s*(?:no|number|#)?|பொருள்\s*ரசீது)\s*[:\-#]?\s*([A-Z0-9][A-Z0-9/\-]{2,})",
    re.IGNORECASE,
)
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})\b")
QTY_RE = re.compile(
    r"(?:qty|quantity|அளவு|எண்ணிக்கை)\s*[:\-=]?\s*([0-9]+(?:\.[0-9]+)?)\s*(pcs|nos|kg|box|set|units|எண்|கிலோ)?",
    re.IGNORECASE,
)
PRICE_RE = re.compile(
    r"(?:unit\s*price|rate|price|விலை)\s*[:\-=]?\s*(?:rs\.?|inr|₹)?\s*([0-9,]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
GST_RATE_RE = re.compile(
    r"(?:gst|tax|வரி|ஜிஎஸ்டி)\s*[@:\-]?\s*([0-9]+(?:\.[0-9]+)?)\s*%",
    re.IGNORECASE,
)
TOTAL_RE = re.compile(
    r"(?:grand\s*total|total|amount|மொத்தம்|மொத்த\s*தொகை)\s*[:\-=]?\s*(?:rs\.?|inr|₹)?\s*([0-9,]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
ITEM_RE = re.compile(
    r"(?:item|product|description|பொருள்)\s*[:\-]\s*([^\n,;]+)",
    re.IGNORECASE,
)
SUPPLIER_RE = re.compile(
    r"(?:supplier|vendor|from|நிறுவனம்|விற்பனையாளர்)\s*[:\-]\s*([^\n,;]+)",
    re.IGNORECASE,
)


def _dec(val: str | None) -> Decimal | None:
    if not val:
        return None
    try:
        return Decimal(val.replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def detect_language(text: str | None, preferred: str = "auto") -> Literal["en", "ta"]:
    """Detect Tamil vs English deterministically unless explicitly overridden."""
    if preferred == "ta":
        return "ta"
    if preferred == "en":
        return "en"
    if text and TAMIL_RANGE_RE.search(text):
        return "ta"
    return "en"


def extract_business_fields_from_text(
    text: str,
    language: Literal["en", "ta"],
    channel: Literal["web_text", "voice", "whatsapp", "document"],
    source_reference: str | None = None,
) -> NormalizedBusinessPayload:
    """Extract normalized financial fields from English or Tamil text without guessing."""
    cleaned = (text or "").strip()
    gstin_m = GSTIN_RE.search(cleaned.upper())
    inv_m = INV_RE.search(cleaned)
    po_m = PO_RE.search(cleaned)
    grn_m = GRN_RE.search(cleaned)
    date_m = DATE_RE.search(cleaned)
    qty_m = QTY_RE.search(cleaned)
    price_m = PRICE_RE.search(cleaned)
    gst_m = GST_RATE_RE.search(cleaned)
    tot_m = TOTAL_RE.search(cleaned)
    item_m = ITEM_RE.search(cleaned)
    sup_m = SUPPLIER_RE.search(cleaned)

    qty = _dec(qty_m.group(1)) if qty_m else None
    unit = (qty_m.group(2).upper() if qty_m and qty_m.group(2) else None)
    unit_price = _dec(price_m.group(1)) if price_m else None
    gst_rate = _dec(gst_m.group(1)) if gst_m else None
    grand_total = _dec(tot_m.group(1)) if tot_m else None
    item_desc = item_m.group(1).strip() if item_m else None

    items: list[NormalizedLineItem] = []
    if item_desc or qty is not None or unit_price is not None:
        taxable = (
            (qty * unit_price).quantize(Decimal("0.01"))
            if qty is not None and unit_price is not None
            else None
        )
        tax_amt = (
            (taxable * gst_rate / Decimal("100")).quantize(Decimal("0.01"))
            if taxable is not None and gst_rate is not None
            else None
        )
        line_tot = (
            (taxable + tax_amt).quantize(Decimal("0.01"))
            if taxable is not None and tax_amt is not None
            else taxable
        )
        items.append(
            NormalizedLineItem(
                description=item_desc or "Unspecified Item",
                quantity=qty,
                unit=unit or "PCS",
                unit_price=unit_price,
                taxable_value=taxable,
                gst_rate=gst_rate,
                line_total=line_tot,
            )
        )

    missing_fields: list[str] = []
    uncertain_fields: list[str] = []

    if not inv_m:
        missing_fields.append("invoice_number")
    if not gstin_m:
        missing_fields.append("supplier_gstin")
    if not po_m:
        missing_fields.append("po_number")
    if qty is None:
        missing_fields.append("quantity")
    if unit_price is None:
        missing_fields.append("unit_price")
    if grand_total is None:
        missing_fields.append("grand_total")
    if "unclear" in cleaned.lower() or "தெளிவற்ற" in cleaned or "?" in cleaned:
        uncertain_fields.append("ambiguous_input")

    found_count = 6 - len(missing_fields)
    confidence = (Decimal(max(0, found_count)) / Decimal("6")).quantize(Decimal("0.01"))

    return NormalizedBusinessPayload(
        supplier_name=sup_m.group(1).strip() if sup_m else None,
        supplier_gstin=gstin_m.group(1) if gstin_m else None,
        po_number=po_m.group(1).upper() if po_m else None,
        grn_number=grn_m.group(1).upper() if grn_m else None,
        invoice_number=inv_m.group(1).upper() if inv_m else None,
        invoice_date=date_m.group(1) if date_m else None,
        items=items,
        grand_total=grand_total,
        source_channel=channel,
        original_language=language,
        extraction_confidence=confidence,
        source_reference=source_reference,
        missing_fields=missing_fields,
        uncertain_fields=uncertain_fields,
    )


LOCALIZED_CLARIFICATIONS = {
    "invoice_number": (
        "Please provide the exact Supplier Invoice Number before verification can proceed.",
        "சரிபார்ப்பைத் தொடர சப்ளையர் ரசீது எண்ணை (Invoice Number) தெளிவாக வழங்கவும்.",
    ),
    "supplier_gstin": (
        "Supplier GSTIN is missing. Please confirm the 15-character GSTIN on the invoice.",
        "சப்ளையர் GSTIN இல்லை. ரசீதில் உள்ள 15 இலக்க GSTIN எண்ணை உறுதிப்படுத்தவும்.",
    ),
    "po_number": (
        "Please provide the linked Purchase Order (PO) number for three-way matching.",
        "மூன்று-வழி சரிபார்ப்பிற்கு தொடர்புடைய கொள்முதல் ஆணை (PO) எண்ணை வழங்கவும்.",
    ),
    "quantity": (
        "Product quantity is missing or unclear. Please confirm the exact billed quantity.",
        "பொருளின் எண்ணிக்கை (Quantity) தெளிவாக இல்லை. சரியான அளவை உறுதிப்படுத்தவும்.",
    ),
    "unit_price": (
        "Unit price is missing. Please confirm the billed unit price in INR.",
        "ஒரு யூனிட் விலை இல்லை. ரசீதில் உள்ள விலையை (INR) உறுதிப்படுத்தவும்.",
    ),
    "grand_total": (
        "Invoice grand total is missing. Please confirm the final invoice amount in INR.",
        "ரசீதின் மொத்தத் தொகை (Grand Total) இல்லை. சரியான தொகையை உறுதிப்படுத்தவும்.",
    ),
    "uncertain_semantic_match": (
        "Product descriptions differ across PO, GRN, and Invoice. Please confirm whether they refer to the same item.",
        "PO, GRN மற்றும் ரசீது ஆகியவற்றில் பொருளின் பெயர் வேறுபடுகிறது. இவை ஒரே பொருளா என்பதை உறுதிப்படுத்தவும்.",
    ),
    "audio_unclear": (
        "Audio transcription confidence is low. Please repeat or type the invoice number, quantity, and total.",
        "குரல் பதிவின் தெளிவு குறைவாக உள்ளது. ரசீது எண், அளவு மற்றும் மொத்தத் தொகையை மீண்டும் அனுப்பவும்.",
    ),
    "document_unreadable": (
        "The uploaded scan could not be read clearly. Please upload a sharper image/PDF or enter the invoice number and GSTIN.",
        "பதிவேற்றிய ஆவணத்தைப் படிக்க முடியவில்லை. தெளிவான படம்/PDF ஐப் பதிவேற்றவும் அல்லது ரசீது எண் மற்றும் GSTIN ஐ உள்ளிடவும்.",
    ),
}


def get_localized_clarification(field_name: str, language: Literal["en", "ta"]) -> tuple[str, str, str]:
    """Return (question_en, question_ta, selected_question) for a missing/uncertain field."""
    q_en, q_ta = LOCALIZED_CLARIFICATIONS.get(
        field_name,
        (
            f"Please clarify the value for '{field_name}'.",
            f"'{field_name}' மதிப்பைத் தெளிவுபடுத்தவும்.",
        ),
    )
    return q_en, q_ta, (q_ta if language == "ta" else q_en)


def build_localized_status_message(
    language: Literal["en", "ta"],
    outcome: str,
    discrepancy_amount: Decimal,
    requires_human_approval: bool = True,
) -> str:
    """Build a safe, human-gated status message in English or Tamil."""
    if language == "ta":
        if outcome in {"MATCHED", "MATCHED_WITH_TOLERANCE"}:
            return (
                f"மூன்று-வழி சரிபார்ப்பு முடிந்தது: {outcome}. வேறுபாடு: INR {discrepancy_amount}. "
                "அங்கீகரிக்கப்பட்ட நிதி மேலாளர் ஒப்புதலுக்காகக் காத்திருக்கிறது."
            )
        return (
            f"சரிபார்ப்பு எச்சரிக்கை ({outcome}): INR {discrepancy_amount} வேறுபாடு கண்டறியப்பட்டது. "
            "மனித மதிப்பாய்வு மற்றும் ஒப்புதல் தேவை."
        )
    if outcome in {"MATCHED", "MATCHED_WITH_TOLERANCE"}:
        return (
            f"Three-way verification completed with outcome {outcome} (variance INR {discrepancy_amount}). "
            + ("Pending authorized human approval." if requires_human_approval else "")
        ).strip()
    return (
        f"Verification held ({outcome}): discrepancy of INR {discrepancy_amount} detected. "
        "Routed for human review and approval."
    )
