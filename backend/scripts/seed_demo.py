"""Seed the configured database with clearly labelled demonstration data."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select

from app.db.models import GoodsReceipt, Invoice, PurchaseOrder, Supplier
from app.db.session import SessionLocal


def seed() -> None:
    data_path = Path(__file__).resolve().parents[2] / "sample_data" / "demo_transactions.json"
    payload = json.loads(data_path.read_text(encoding="utf-8"))

    with SessionLocal() as db:
        supplier_map: dict[str, Supplier] = {}
        for s in payload["suppliers"]:
            existing = db.scalar(select(Supplier).where(Supplier.gstin == s["gstin"]))
            if existing is None:
                existing = Supplier(**s)
                db.add(existing)
                db.flush()
            supplier_map[s["gstin"]] = existing

        po_map: dict[str, PurchaseOrder] = {}
        for p in payload["purchase_orders"]:
            existing_po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == p["po_number"]))
            if existing_po is None:
                existing_po = PurchaseOrder(
                    po_number=p["po_number"],
                    supplier_id=supplier_map[p["supplier_gstin"]].id,
                    order_date=date.fromisoformat(p["order_date"]),
                    subtotal_amount=Decimal(p["subtotal_amount"]),
                    tax_amount=Decimal(p["tax_amount"]),
                    total_amount=Decimal(p["total_amount"]),
                )
                db.add(existing_po)
                db.flush()
            po_map[p["po_number"]] = existing_po

        # Create GRN for first PO only to demonstrate a missing-GRN + amount mismatch on second
        first_po = po_map["PO-2026-101"]
        if db.scalar(select(GoodsReceipt).where(GoodsReceipt.grn_number == "GRN-2026-101")) is None:
            db.add(
                GoodsReceipt(
                    grn_number="GRN-2026-101",
                    purchase_order_id=first_po.id,
                    supplier_id=first_po.supplier_id,
                    receipt_date=date(2026, 11, 14),
                )
            )

        for inv in payload["invoices"]:
            sup = supplier_map[inv["supplier_gstin"]]
            existing_inv = db.scalar(
                select(Invoice).where(
                    Invoice.supplier_id == sup.id,
                    Invoice.invoice_number == inv["invoice_number"],
                )
            )
            if existing_inv is None:
                db.add(
                    Invoice(
                        invoice_number=inv["invoice_number"],
                        supplier_id=sup.id,
                        purchase_order_id=po_map[inv["po_number"]].id,
                        invoice_date=date.fromisoformat(inv["invoice_date"]),
                        subtotal_amount=Decimal(inv["subtotal_amount"]),
                        cgst_amount=Decimal(inv["cgst_amount"]),
                        sgst_amount=Decimal(inv["sgst_amount"]),
                        total_amount=Decimal(inv["total_amount"]),
                    )
                )

        db.commit()
    print("Seeded demonstration data successfully.")


if __name__ == "__main__":
    seed()
