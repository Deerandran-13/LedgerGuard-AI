"""Reproducible PostgreSQL 16 verification script for LedgerGuard AI.

Run after `docker compose up -d postgres` and `alembic upgrade head`.
"""

import os
import sys
import uuid

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.db.models import AuditLog, Document, DocumentExtraction


def main() -> int:
    db_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://ledgerguard:ledgerguard_dev_pass@localhost:5432/ledgerguard_db",
    )
    if not db_url.startswith("postgresql"):
        print("ERROR: DATABASE_URL must point to PostgreSQL.")
        return 2

    engine = create_engine(db_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            version = conn.execute(text("SELECT version()")).scalar_one()
            print(f"POSTGRES_CONNECTED: {version}")

        SessionLocal = sessionmaker(bind=engine)
        with SessionLocal() as db:
            doc = Document(
                category="SUPPLIER_INVOICE",
                original_filename="pg_verify.pdf",
                stored_filename=f"{uuid.uuid4().hex}.pdf",
                content_type="application/pdf",
                detected_mime_type="application/pdf",
                file_size_bytes=128,
                storage_path="/tmp/pg_verify.pdf",
                sha256_checksum="0" * 64,
                extraction_status="completed",
            )
            db.add(doc)
            db.flush()

            ext = DocumentExtraction(
                document_id=doc.id,
                detected_category="SUPPLIER_INVOICE",
                processing_status="completed",
                extraction_provider="PG_VERIFY",
                processing_duration_ms=10,
                extracted_data={"document_type": "SUPPLIER_INVOICE", "items": []},
                uncertain_fields=[],
                validation_errors=[],
            )
            log = AuditLog(
                actor_name="pg_verify",
                action="PG_VERIFICATION",
                entity_type="Document",
                entity_id=str(doc.id),
            )
            db.add_all([ext, log])
            db.commit()
            print(f"POSTGRES_JSONB_AND_AUDIT_OK: doc_id={doc.id}, extraction_id={ext.id}")
        return 0
    except Exception as exc:
        print(f"POSTGRES_ERROR: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
