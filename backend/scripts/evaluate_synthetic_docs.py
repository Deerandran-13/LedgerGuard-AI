"""Synthetic 6-document evaluation benchmark for LedgerGuard AI Day 2.5."""

import hashlib
import json
import tempfile
import uuid
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.models import Document
from app.document_processing.extraction_pipeline import process_document_pipeline


def _make_pdf_with_table(
    header_lines: list[str],
    table_rows: list[list[str]],
    footer_lines: list[str],
) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 40
    for line in header_lines:
        page.insert_text((40, y), line, fontsize=10)
        y += 16

    if table_rows:
        y += 8
        col_widths = [180, 60, 45, 45, 70, 55, 75]
        row_h = 20
        for r_idx, row in enumerate(table_rows):
            x = 40
            for c_idx, cell in enumerate(row):
                w = col_widths[c_idx] if c_idx < len(col_widths) else 65
                rect = pymupdf.Rect(x, y, x + w, y + row_h)
                page.draw_rect(rect, color=(0.2, 0.2, 0.2), width=0.5)
                page.insert_text((x + 4, y + 14), cell, fontsize=8.5)
                x += w
            y += row_h

    y += 16
    for line in footer_lines:
        page.insert_text((40, y), line, fontsize=10)
        y += 16

    return doc.tobytes()


def _make_scanned_png(lines: list[str]) -> bytes:
    img = Image.new("RGB", (950, 480), color="white")
    draw = ImageDraw.Draw(img)
    y = 28
    for line in lines:
        draw.text((30, y), line, fill="black")
        y += 30
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def run_evaluation() -> list[dict]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)

    cases = [
        {
            "name": "1_digital_gst_invoice",
            "ext": "pdf",
            "bytes": _make_pdf_with_table(
                [
                    "TAX INVOICE",
                    "Supplier: Bharat Precision Pvt Ltd",
                    "GSTIN: 27AABCB1234F1Z5",
                    "Invoice No: INV-DIG-001",
                    "Invoice Date: 2026-11-20",
                    "PO Number: PO-2026-101",
                ],
                [
                    ["Description", "HSN", "Qty", "Unit", "Unit Price", "GST %", "Total"],
                    ["CNC Steel Shaft", "7326", "10", "Nos", "1000.00", "18%", "11800.00"],
                ],
                ["Subtotal: 10000.00", "CGST: 900.00", "SGST: 900.00", "Grand Total: 11800.00"],
            ),
            "expected": {
                "gstin": "27AABCB1234F1Z5",
                "invoice_number": "INV-DIG-001",
                "grand_total": "11800.00",
                "item_count": 1,
                "valid_gst": True,
            },
        },
        {
            "name": "2_scanned_gst_invoice_png",
            "ext": "png",
            "bytes": _make_scanned_png(
                [
                    "TAX INVOICE",
                    "Supplier: Kaveri Packaging Solutions",
                    "GSTIN: 29AADCK5678M1Z2",
                    "Invoice No: INV-SCN-002",
                    "Invoice Date: 2026-11-21",
                    "Subtotal: 5000.00",
                    "CGST: 450.00",
                    "SGST: 450.00",
                    "Grand Total: 5900.00",
                ]
            ),
            "expected": {
                "gstin": "29AADCK5678M1Z2",
                "invoice_number": "INV-SCN-002",
                "grand_total": "5900.00",
                "item_count": 0,
                "valid_gst": True,
            },
        },
        {
            "name": "3_multi_row_invoice",
            "ext": "pdf",
            "bytes": _make_pdf_with_table(
                [
                    "TAX INVOICE",
                    "Supplier: Apex Industrial Supplies",
                    "GSTIN: 27AABCA9999K1Z1",
                    "Invoice No: INV-MUL-003",
                    "Invoice Date: 2026-11-22",
                ],
                [
                    ["Description", "HSN", "Qty", "Unit", "Unit Price", "GST %", "Total"],
                    ["Ball Bearing 6205", "8482", "20", "Pcs", "250.00", "18%", "5900.00"],
                    ["Industrial Grease", "2710", "5", "Kg", "400.00", "18%", "2360.00"],
                    ["Safety Gloves", "4015", "10", "Nos", "100.00", "12%", "1120.00"],
                ],
                ["Subtotal: 8000.00", "Total Tax: 1380.00", "Grand Total: 9380.00"],
            ),
            "expected": {
                "gstin": "27AABCA9999K1Z1",
                "invoice_number": "INV-MUL-003",
                "grand_total": "9380.00",
                "item_count": 3,
                "valid_gst": True,
            },
        },
        {
            "name": "4_cgst_sgst_with_round_off",
            "ext": "pdf",
            "bytes": _make_pdf_with_table(
                [
                    "TAX INVOICE",
                    "Supplier: Deccan Fasteners",
                    "GSTIN: 36AABCD1111E1Z9",
                    "Invoice No: INV-CGST-004",
                    "Invoice Date: 2026-11-23",
                ],
                [],
                [
                    "Subtotal: 1000.40",
                    "CGST @ 9%: 90.04",
                    "SGST @ 9%: 90.04",
                    "Round Off: -0.48",
                    "Grand Total: 1180.00",
                ],
            ),
            "expected": {
                "gstin": "36AABCD1111E1Z9",
                "invoice_number": "INV-CGST-004",
                "grand_total": "1180.00",
                "item_count": 0,
                "valid_gst": True,
            },
        },
        {
            "name": "5_igst_interstate_invoice",
            "ext": "pdf",
            "bytes": _make_pdf_with_table(
                [
                    "TAX INVOICE",
                    "Supplier: Gujarat Polymers Ltd",
                    "GSTIN: 24AABCG2222H1Z3",
                    "Invoice No: INV-IGST-005",
                    "Invoice Date: 2026-11-24",
                ],
                [],
                ["Subtotal: 20000.00", "IGST @ 18%: 3600.00", "Grand Total: 23600.00"],
            ),
            "expected": {
                "gstin": "24AABCG2222H1Z3",
                "invoice_number": "INV-IGST-005",
                "grand_total": "23600.00",
                "item_count": 0,
                "valid_gst": True,
            },
        },
        {
            "name": "6_missing_unreadable_fields",
            "ext": "pdf",
            "bytes": _make_pdf_with_table(
                ["TAX INVOICE", "Invoice No: INV-INC-006"],
                [],
                ["Amount due upon receipt"],
            ),
            "expected": {
                "gstin": None,
                "invoice_number": "INV-INC-006",
                "grand_total": None,
                "item_count": 0,
                "valid_gst": False,
            },
        },
    ]

    report = []
    with tempfile.TemporaryDirectory() as tmpdir, SessionLocal() as db:
        for case in cases:
            file_path = Path(tmpdir) / f"{uuid.uuid4().hex}.{case['ext']}"
            file_path.write_bytes(case["bytes"])
            doc = Document(
                category="SUPPLIER_INVOICE",
                original_filename=f"{case['name']}.{case['ext']}",
                stored_filename=file_path.name,
                content_type="application/pdf" if case["ext"] == "pdf" else "image/png",
                detected_mime_type="application/pdf" if case["ext"] == "pdf" else "image/png",
                file_size_bytes=len(case["bytes"]),
                storage_path=str(file_path),
                sha256_checksum=hashlib.sha256(case["bytes"]).hexdigest(),
                extraction_status="uploaded",
            )
            db.add(doc)
            db.flush()

            ext_res = process_document_pipeline(db, doc)
            data = ext_res.extracted_data
            exp = case["expected"]

            field_checks = [
                data.get("supplier", {}).get("gstin") == exp["gstin"],
                data.get("invoice", {}).get("invoice_number") == exp["invoice_number"],
                data.get("totals", {}).get("grand_total") == exp["grand_total"],
            ]
            items_matched = len(data.get("items", [])) == exp["item_count"]
            gst_errors = [e for e in ext_res.validation_errors if "GSTIN" in e]
            gst_ok = (len(gst_errors) == 0) == exp["valid_gst"]
            total_errors = [e for e in ext_res.validation_errors if "Grand total" in e]

            report.append(
                {
                    "case": case["name"],
                    "provider": ext_res.extraction_provider,
                    "status": ext_res.processing_status,
                    "duration_ms": ext_res.processing_duration_ms,
                    "fields_matched": f"{sum(field_checks)}/{len(field_checks)}",
                    "items_extracted": len(data.get("items", [])),
                    "items_expected": exp["item_count"],
                    "items_matched": items_matched,
                    "total_consistent": len(total_errors) == 0,
                    "gst_validation_ok": gst_ok,
                    "validation_errors_count": len(ext_res.validation_errors),
                }
            )
    return report


if __name__ == "__main__":
    print(json.dumps(run_evaluation(), indent=2))
