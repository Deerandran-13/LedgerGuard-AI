"""Line-item table extraction for PDFs (PyMuPDF find_tables) and OCR/text rows."""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

HSN_RE = re.compile(r"\b(\d{4,8})\b")
UNIT_WORDS = {"nos", "pcs", "kg", "kgs", "box", "boxes", "ltr", "mtr", "unit", "units", "set"}
TABLE_HEADER_RE = re.compile(
    r"(description|item|particulars).*(qty|quantity).*(rate|price|amount|total)",
    re.IGNORECASE,
)


def _dec(raw: Any) -> Decimal | None:
    if raw is None:
        return None
    cleaned = str(raw).replace(",", "").replace("₹", "").replace("Rs.", "").replace("INR", "").strip()
    cleaned = cleaned.rstrip("%").strip()
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


@dataclass
class TableExtractionResult:
    items: list[dict[str, Any]] = field(default_factory=list)
    table_header_detected: bool = False
    warnings: list[str] = field(default_factory=list)


def _normalize_header(cell: str | None) -> str:
    if not cell:
        return ""
    return re.sub(r"\s+", " ", cell.strip().lower())


def _map_columns(headers: list[str]) -> dict[str, int]:
    col_map: dict[str, int] = {}
    for idx, h in enumerate(headers):
        if any(k in h for k in ("desc", "item", "product", "particular")):
            col_map.setdefault("description", idx)
        elif "hsn" in h or "sac" in h:
            col_map.setdefault("hsn_sac_code", idx)
        elif "qty" in h or "quantity" in h:
            col_map.setdefault("quantity", idx)
        elif h == "unit" or "uom" in h:
            col_map.setdefault("unit", idx)
        elif "rate" in h or "unit price" in h or "price" in h:
            col_map.setdefault("unit_price", idx)
        elif "disc" in h:
            col_map.setdefault("discount", idx)
        elif "taxable" in h:
            col_map.setdefault("taxable_amount", idx)
        elif "gst %" in h or "gst rate" in h or "tax %" in h or h == "gst":
            col_map.setdefault("gst_rate", idx)
        elif "cgst" in h:
            col_map.setdefault("cgst", idx)
        elif "sgst" in h:
            col_map.setdefault("sgst", idx)
        elif "igst" in h:
            col_map.setdefault("igst", idx)
        elif "total" in h or "amount" in h:
            col_map.setdefault("total", idx)
    return col_map


def extract_pdf_tables(file_path: Path, max_pages: int = 25) -> TableExtractionResult:
    """Extract structured line-item rows from PDF vector tables using PyMuPDF."""
    import pymupdf

    result = TableExtractionResult()
    with pymupdf.open(str(file_path)) as doc:
        for page_idx in range(min(len(doc), max_pages)):
            page = doc.load_page(page_idx)
            finder = page.find_tables()
            for table in getattr(finder, "tables", []):
                rows = table.extract()
                if not rows or len(rows) < 2:
                    continue
                headers = [_normalize_header(c) for c in rows[0]]
                col_map = _map_columns(headers)
                if "description" not in col_map and "total" not in col_map:
                    continue
                result.table_header_detected = True

                for row_idx, row in enumerate(rows[1:], start=1):
                    cells = [str(c).strip() if c is not None else "" for c in row]
                    if not any(cells):
                        continue
                    joined = " ".join(cells).lower()
                    if any(skip in joined for skip in ("subtotal", "grand total", "total tax")):
                        continue

                    desc = cells[col_map["description"]] if "description" in col_map else None
                    if not desc:
                        continue

                    def _get_dec(field_key: str) -> str | None:
                        if field_key not in col_map:
                            return None
                        val = _dec(cells[col_map[field_key]])
                        return str(val) if val is not None else None

                    item = {
                        "description": desc,
                        "hsn_sac_code": (
                            cells[col_map["hsn_sac_code"]] or None
                            if "hsn_sac_code" in col_map
                            else None
                        ),
                        "quantity": _get_dec("quantity"),
                        "unit": (
                            cells[col_map["unit"]] or None
                            if "unit" in col_map
                            else None
                        ),
                        "unit_price": _get_dec("unit_price"),
                        "discount": _get_dec("discount"),
                        "taxable_amount": _get_dec("taxable_amount"),
                        "gst_rate": _get_dec("gst_rate"),
                        "cgst": _get_dec("cgst"),
                        "sgst": _get_dec("sgst"),
                        "igst": _get_dec("igst"),
                        "total": _get_dec("total"),
                        "source_page": page_idx + 1,
                        "row_index": row_idx,
                    }
                    result.items.append(item)
    return result


# Fallback text-line parser for digital text or OCR lines when no vector table is present
TEXT_ROW_RE = re.compile(
    r"^(?P<desc>[A-Za-z][A-Za-z0-9\s\-/.,()]{2,}?)\s+"
    r"(?:(?P<hsn>\d{4,8})\s+)?"
    r"(?P<qty>\d+(?:\.\d+)?)\s+"
    r"(?:(?P<unit>Nos|Pcs|Kg|Kgs|Box|Boxes|Ltr|Mtr|Units?|Set)\s+)?"
    r"(?P<price>\d[\d,]*\.\d{2})\s+"
    r"(?:(?P<gst>\d{1,2}(?:\.\d{1,2})?)%\s+)?"
    r"(?P<total>\d[\d,]*\.\d{2})$",
    re.IGNORECASE,
)


def extract_text_line_items(text: str) -> TableExtractionResult:
    """Parse structured line items from extracted text or OCR lines."""
    result = TableExtractionResult()
    if TABLE_HEADER_RE.search(text):
        result.table_header_detected = True

    current_page = 1
    row_counter = 0
    for raw_line in text.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        page_match = re.match(r"^---\s*Page\s+(\d+)", line)
        if page_match:
            current_page = int(page_match.group(1))
            continue

        m = TEXT_ROW_RE.match(line)
        if not m:
            continue
        desc = m.group("desc").strip()
        if any(
            skip in desc.lower()
            for skip in ("subtotal", "grand total", "taxable", "cgst", "sgst", "igst", "round off")
        ):
            continue

        row_counter += 1
        qty = _dec(m.group("qty"))
        price = _dec(m.group("price"))
        gst = _dec(m.group("gst"))
        total = _dec(m.group("total"))
        taxable = (
            str((qty * price).quantize(Decimal("0.01")))
            if qty is not None and price is not None
            else None
        )

        result.items.append(
            {
                "description": desc,
                "hsn_sac_code": m.group("hsn"),
                "quantity": str(qty) if qty is not None else None,
                "unit": m.group("unit"),
                "unit_price": str(price.quantize(Decimal("0.01"))) if price is not None else None,
                "discount": None,
                "taxable_amount": taxable,
                "gst_rate": str(gst) if gst is not None else None,
                "cgst": None,
                "sgst": None,
                "igst": None,
                "total": str(total.quantize(Decimal("0.01"))) if total is not None else None,
                "source_page": current_page,
                "row_index": row_counter,
            }
        )

    if result.table_header_detected and not result.items:
        result.warnings.append(
            "Line-item table header detected but rows could not be reliably parsed; manual review required."
        )
    return result
