import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import BaseModel, Field

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
ALLOWED_GST_RATES = {
    Decimal("0"),
    Decimal("0.00"),
    Decimal("5"),
    Decimal("5.00"),
    Decimal("12"),
    Decimal("12.00"),
    Decimal("18"),
    Decimal("18.00"),
    Decimal("28"),
    Decimal("28.00"),
}


class SupplierInfo(BaseModel):
    name: str | None = None
    gstin: str | None = None
    address: str | None = None


class InvoiceHeader(BaseModel):
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    purchase_order_number: str | None = None
    currency: str = "INR"


class InvoiceLineItem(BaseModel):
    description: str | None = None
    hsn_sac_code: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    discount: Decimal | None = None
    taxable_amount: Decimal | None = None
    gst_rate: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    total: Decimal | None = None
    source_page: int | None = None
    row_index: int | None = None


class InvoiceTotals(BaseModel):
    subtotal: Decimal | None = None
    total_discount: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    total_tax: Decimal | None = None
    round_off: Decimal | None = None
    grand_total: Decimal | None = None


class ExtractionMetadata(BaseModel):
    confidence: float | None = None
    uncertain_fields: list[str] = Field(default_factory=list)
    source_pages: list[int] = Field(default_factory=list)
    sie_request_id: str | None = None
    sie_model: str | None = None
    sie_entities: list[dict[str, Any]] = Field(default_factory=list)
    conflicts: list[dict[str, Any]] = Field(default_factory=list)


class SupplierInvoiceExtraction(BaseModel):
    document_type: Literal["SUPPLIER_INVOICE"] = "SUPPLIER_INVOICE"
    supplier: SupplierInfo = Field(default_factory=SupplierInfo)
    invoice: InvoiceHeader = Field(default_factory=InvoiceHeader)
    items: list[InvoiceLineItem] = Field(default_factory=list)
    totals: InvoiceTotals = Field(default_factory=InvoiceTotals)
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


class PurchaseOrderHeader(BaseModel):
    po_number: str | None = None
    order_date: str | None = None
    delivery_date: str | None = None
    currency: str = "INR"


class PurchaseOrderLineItem(BaseModel):
    sku: str | None = None
    description: str | None = None
    hsn_sac_code: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    gst_rate: Decimal | None = None
    line_total: Decimal | None = None


class PurchaseOrderExtraction(BaseModel):
    document_type: Literal["PURCHASE_ORDER"] = "PURCHASE_ORDER"
    supplier: SupplierInfo = Field(default_factory=SupplierInfo)
    purchase_order: PurchaseOrderHeader = Field(default_factory=PurchaseOrderHeader)
    items: list[PurchaseOrderLineItem] = Field(default_factory=list)
    totals: InvoiceTotals = Field(default_factory=InvoiceTotals)
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


class GoodsReceiptHeader(BaseModel):
    grn_number: str | None = None
    receipt_date: str | None = None
    purchase_order_number: str | None = None


class GoodsReceiptLineItem(BaseModel):
    sku: str | None = None
    description: str | None = None
    received_quantity: Decimal | None = None
    accepted_quantity: Decimal | None = None
    rejected_quantity: Decimal | None = None
    unit: str | None = None


class GoodsReceiptNoteExtraction(BaseModel):
    document_type: Literal["GOODS_RECEIPT_NOTE"] = "GOODS_RECEIPT_NOTE"
    supplier: SupplierInfo = Field(default_factory=SupplierInfo)
    goods_receipt: GoodsReceiptHeader = Field(default_factory=GoodsReceiptHeader)
    items: list[GoodsReceiptLineItem] = Field(default_factory=list)
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


def _to_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def is_valid_gstin(gstin: str | None) -> bool:
    if not gstin:
        return False
    return bool(GSTIN_RE.match(gstin.strip().upper()))


def _is_valid_iso_date(value: str | None) -> bool:
    if not value:
        return False
    try:
        date.fromisoformat(value.strip())
        return True
    except ValueError:
        return False


def validate_extraction_payload(
    document_type: str, raw_payload: dict[str, Any]
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Validate structured extraction against type-specific Pydantic schemas and financial rules.

    Never invents missing values; preserves null and reports uncertain/invalid fields honestly.
    """
    uncertain_fields: list[str] = list(
        raw_payload.get("extraction_metadata", {}).get("uncertain_fields", [])
    )
    validation_errors: list[str] = []

    if document_type == "SUPPLIER_INVOICE":
        model = SupplierInvoiceExtraction.model_validate(raw_payload)
        if not model.supplier.name:
            uncertain_fields.append("supplier.name")
            validation_errors.append("Missing mandatory field: supplier.name")
        if not model.supplier.gstin:
            uncertain_fields.append("supplier.gstin")
            validation_errors.append("Missing mandatory field: supplier.gstin")
        elif not is_valid_gstin(model.supplier.gstin):
            uncertain_fields.append("supplier.gstin")
            validation_errors.append(f"Invalid GSTIN format: '{model.supplier.gstin}'")

        if not model.invoice.invoice_number:
            uncertain_fields.append("invoice.invoice_number")
            validation_errors.append("Missing mandatory field: invoice.invoice_number")
        if not model.invoice.invoice_date:
            uncertain_fields.append("invoice.invoice_date")
            validation_errors.append("Missing mandatory field: invoice.invoice_date")
        elif not _is_valid_iso_date(model.invoice.invoice_date):
            uncertain_fields.append("invoice.invoice_date")
            validation_errors.append(
                f"Invalid invoice_date format (expected YYYY-MM-DD): '{model.invoice.invoice_date}'"
            )

        for idx, item in enumerate(model.items):
            if item.quantity is not None and item.quantity <= Decimal("0"):
                validation_errors.append(f"items[{idx}].quantity must be positive")
            if item.unit_price is not None and item.unit_price < Decimal("0"):
                validation_errors.append(f"items[{idx}].unit_price cannot be negative")
            if item.gst_rate is not None and item.gst_rate not in ALLOWED_GST_RATES:
                validation_errors.append(
                    f"items[{idx}].gst_rate '{item.gst_rate}' is outside standard Indian GST slabs"
                )
            if (
                item.quantity is not None
                and item.unit_price is not None
                and item.taxable_amount is not None
            ):
                discount = item.discount or Decimal("0.00")
                expected_taxable = (item.quantity * item.unit_price - discount).quantize(
                    Decimal("0.01")
                )
                if abs(expected_taxable - item.taxable_amount.quantize(Decimal("0.01"))) > Decimal(
                    "1.00"
                ):
                    validation_errors.append(
                        f"items[{idx}] taxable_amount ({item.taxable_amount}) differs from quantity*unit_price-discount ({expected_taxable})"
                    )

        if (
            model.totals.subtotal is not None
            and model.totals.total_tax is not None
            and model.totals.grand_total is not None
        ):
            round_off = model.totals.round_off or Decimal("0.00")
            discount = model.totals.total_discount or Decimal("0.00")
            expected_grand = (
                model.totals.subtotal - discount + model.totals.total_tax + round_off
            ).quantize(Decimal("0.01"))
            actual_grand = model.totals.grand_total.quantize(Decimal("0.01"))
            if abs(expected_grand - actual_grand) > Decimal("1.00"):
                validation_errors.append(
                    f"Grand total mismatch: expected {expected_grand}, extracted {actual_grand}"
                )
        elif model.totals.grand_total is None:
            uncertain_fields.append("totals.grand_total")
            validation_errors.append("Missing mandatory field: totals.grand_total")

        item_totals = [it.total for it in model.items if it.total is not None]
        if item_totals and model.totals.grand_total is not None and model.totals.subtotal is None:
            items_sum = sum(item_totals, Decimal("0.00")).quantize(Decimal("0.01"))
            if abs(items_sum - model.totals.grand_total.quantize(Decimal("0.01"))) > Decimal("1.00"):
                validation_errors.append(
                    f"Line items sum ({items_sum}) differs from grand_total ({model.totals.grand_total})"
                )

        for conflict in model.extraction_metadata.conflicts:
            field_name = conflict.get("field", "unknown")
            uncertain_fields.append(field_name)
            validation_errors.append(
                f"Extraction conflict on '{field_name}': "
                f"parser='{conflict.get('deterministic')}' vs SIE='{conflict.get('sie')}'"
            )

        deduped_uncertain = sorted(set(uncertain_fields))
        model.extraction_metadata.uncertain_fields = deduped_uncertain
        return model.model_dump(mode="json"), deduped_uncertain, validation_errors

    if document_type == "PURCHASE_ORDER":
        model = PurchaseOrderExtraction.model_validate(raw_payload)
        if not model.purchase_order.po_number:
            uncertain_fields.append("purchase_order.po_number")
            validation_errors.append("Missing mandatory field: purchase_order.po_number")
        if model.supplier.gstin and not is_valid_gstin(model.supplier.gstin):
            uncertain_fields.append("supplier.gstin")
            validation_errors.append(f"Invalid GSTIN format: '{model.supplier.gstin}'")
        for conflict in model.extraction_metadata.conflicts:
            field_name = conflict.get("field", "unknown")
            uncertain_fields.append(field_name)
            validation_errors.append(
                f"Extraction conflict on '{field_name}': "
                f"parser='{conflict.get('deterministic')}' vs SIE='{conflict.get('sie')}'"
            )

        deduped_uncertain = sorted(set(uncertain_fields))
        model.extraction_metadata.uncertain_fields = deduped_uncertain
        return model.model_dump(mode="json"), deduped_uncertain, validation_errors

    if document_type == "GOODS_RECEIPT_NOTE":
        model = GoodsReceiptNoteExtraction.model_validate(raw_payload)
        if not model.goods_receipt.grn_number:
            uncertain_fields.append("goods_receipt.grn_number")
            validation_errors.append("Missing mandatory field: goods_receipt.grn_number")
        for conflict in model.extraction_metadata.conflicts:
            field_name = conflict.get("field", "unknown")
            uncertain_fields.append(field_name)
            validation_errors.append(
                f"Extraction conflict on '{field_name}': "
                f"parser='{conflict.get('deterministic')}' vs SIE='{conflict.get('sie')}'"
            )

        deduped_uncertain = sorted(set(uncertain_fields))
        model.extraction_metadata.uncertain_fields = deduped_uncertain
        return model.model_dump(mode="json"), deduped_uncertain, validation_errors

    validation_errors.append(f"Unsupported or unknown document_type '{document_type}'")
    return raw_payload, sorted(set(uncertain_fields)), validation_errors
