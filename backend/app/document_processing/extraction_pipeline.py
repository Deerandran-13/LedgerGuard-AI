import copy
import time
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.sie_client import get_sie_client
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.db.models import Document, DocumentExtraction
from app.document_processing.document_classifier import classify_document_text
from app.document_processing.image_processor import load_and_preprocess_image
from app.document_processing.ocr_service import run_ocr_on_image_bytes
from app.document_processing.pdf_processor import extract_pdf_pages
from app.document_processing.schema_validator import validate_extraction_payload
from app.document_processing.table_extractor import extract_pdf_tables, extract_text_line_items
from app.services.audit_service import record_audit_log

logger = get_logger(__name__)


def process_document_pipeline(db: Session, document: Document, force: bool = False) -> DocumentExtraction:
    """Execute Stages 2-9 of the document intelligence pipeline and persist to DB."""
    if document.extraction is not None:
        if document.extraction.processing_status == "corrected":
            if force:
                raise AppError(
                    "Cannot overwrite human-verified extraction corrections.",
                    status_code=409,
                    code="CORRECTION_LOCKED",
                )
            return document.extraction
        if not force and document.extraction.processing_status in {"completed", "needs_review"}:
            return document.extraction

    started = time.perf_counter()
    document.extraction_status = "processing"
    db.flush()

    file_path = Path(document.storage_path)
    if not file_path.exists():
        document.extraction_status = "failed"
        db.commit()
        raise AppError("Stored document file is missing on disk.", status_code=404, code="FILE_MISSING")

    ext = file_path.suffix.lower().lstrip(".")
    page_texts: list[str] = []
    source_pages: list[int] = []
    ocr_confidences: list[float] = []
    ocr_warnings: list[str] = []

    try:
        if ext == "pdf":
            pages = extract_pdf_pages(file_path)
            for page in pages:
                source_pages.append(page.page_number)
                if not page.is_scanned and page.text:
                    page_texts.append(f"--- Page {page.page_number} ---\n{page.text}")
                elif page.image_bytes is not None:
                    ocr_res = run_ocr_on_image_bytes(page.image_bytes)
                    if ocr_res.text:
                        page_texts.append(f"--- Page {page.page_number} (OCR) ---\n{ocr_res.text}")
                    if ocr_res.confidence is not None:
                        ocr_confidences.append(ocr_res.confidence)
                    if ocr_res.error:
                        ocr_warnings.append(f"Page {page.page_number}: {ocr_res.error}")
        elif ext in {"png", "jpg", "jpeg"}:
            source_pages.append(1)
            normalized_png = load_and_preprocess_image(file_path)
            ocr_res = run_ocr_on_image_bytes(normalized_png)
            if ocr_res.text:
                page_texts.append(ocr_res.text)
            if ocr_res.confidence is not None:
                ocr_confidences.append(ocr_res.confidence)
            if ocr_res.error:
                ocr_warnings.append(ocr_res.error)
        else:
            raise AppError(
                f"Document extension '.{ext}' is not supported by the extraction pipeline.",
                status_code=400,
                code="UNSUPPORTED_FILE_TYPE",
            )

        combined_text = "\n\n".join(page_texts).strip()
        if not combined_text and ocr_warnings:
            logger.warning(
                "No text extracted for document %s; warnings=%s", document.id, ocr_warnings
            )

        # Stage 4: Classify document type
        classification = classify_document_text(
            combined_text, hint_category=document.category
        )
        detected_category = classification.document_type

        # Stage 5: Structured extraction via SIE client (Mock or Production) + Line-Item Table Extraction
        sie_client = get_sie_client()
        raw_extracted = sie_client.extract_structured(
            text=combined_text,
            document_type=detected_category,
        )

        table_res = extract_pdf_tables(file_path) if ext == "pdf" else None
        if table_res is None or not table_res.items:
            text_table_res = extract_text_line_items(combined_text)
            if text_table_res.items:
                table_res = text_table_res
            elif table_res is None:
                table_res = text_table_res

        if table_res.items and not raw_extracted.get("items"):
            raw_extracted["items"] = table_res.items

        # Preserve honest confidence (only from actual OCR if available; never fabricated)
        avg_confidence = (
            round(sum(ocr_confidences) / len(ocr_confidences), 4)
            if ocr_confidences
            else None
        )
        raw_meta = raw_extracted.setdefault("extraction_metadata", {})
        raw_meta["confidence"] = avg_confidence
        raw_meta["source_pages"] = source_pages
        if table_res.table_header_detected and not table_res.items:
            raw_meta.setdefault("uncertain_fields", []).append("items")

        # Stage 6 & 7: Validate extracted values and identify uncertain fields
        validated_data, uncertain_fields, validation_errors = validate_extraction_payload(
            document_type=detected_category,
            raw_payload=raw_extracted,
        )
        validation_errors.extend(ocr_warnings)
        validation_errors.extend(table_res.warnings)

        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        final_status = "needs_review" if (uncertain_fields or validation_errors) else "completed"

        existing = db.scalar(
            select(DocumentExtraction).where(DocumentExtraction.document_id == document.id)
        )
        if existing is None:
            existing = DocumentExtraction(document_id=document.id)
            db.add(existing)

        existing.detected_category = detected_category
        existing.processing_status = final_status
        existing.extraction_provider = sie_client.provider_name
        existing.model_identifier = sie_client.model_identifier
        existing.processing_duration_ms = duration_ms
        existing.confidence_score = (
            Decimal(str(avg_confidence)) if avg_confidence is not None else None
        )
        existing.extracted_data = validated_data
        existing.original_extracted_data = copy.deepcopy(validated_data)
        existing.uncertain_fields = uncertain_fields
        existing.validation_errors = validation_errors

        document.extraction_status = final_status
        record_audit_log(
            db=db,
            action="DOCUMENT_PROCESSED",
            entity_type="Document",
            entity_id=str(document.id),
            details=(
                f"Processed {detected_category} via {sie_client.provider_name} "
                f"in {duration_ms}ms (status={final_status}, errors={len(validation_errors)})"
            ),
        )
        db.commit()
        db.refresh(existing)
        return existing

    except AppError:
        document.extraction_status = "failed"
        db.commit()
        raise
    except Exception as exc:
        logger.exception("Unexpected pipeline failure for document %s: %s", document.id, exc)
        document.extraction_status = "failed"
        db.commit()
        raise AppError(
            f"Document processing failed: {exc}",
            status_code=500,
            code="PROCESSING_FAILED",
        ) from exc
