from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import AppError
from app.core.security import get_current_user, require_roles
from app.db.models import Document, User
from app.db.session import get_db
from app.document_processing.extraction_pipeline import process_document_pipeline
from app.document_processing.file_validator import (
    normalize_category,
    validate_and_store_upload,
)
from app.document_processing.schema_validator import validate_extraction_payload
from app.schemas.document import (
    BatchUploadResponse,
    DocumentCategory,
    DocumentDetailOut,
    DocumentExtractionOut,
    DocumentOut,
    DocumentStatusOut,
    ExtractionCorrectionRequest,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/documents", tags=["Documents"])


def _get_org_document(db: Session, document_id: UUID, current_user: User) -> Document:
    doc = db.scalar(
        select(Document)
        .options(selectinload(Document.extraction))
        .where(Document.id == document_id)
    )
    if doc is None:
        raise AppError("Document not found", status_code=404, code="NOT_FOUND")
    if current_user.organization_id is not None and doc.organization_id != current_user.organization_id:
        raise AppError(
            "Access denied to document in another organization.",
            status_code=403,
            code="FORBIDDEN_CROSS_ORG",
        )
    return doc


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    category: DocumentCategory = Form("UNKNOWN"),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Validate signature, securely store, and register a single document."""
    normalized_cat = normalize_category(category)
    validated = await validate_and_store_upload(file)

    doc = Document(
        category=normalized_cat,
        original_filename=validated.original_filename,
        stored_filename=validated.stored_filename,
        content_type=file.content_type or "application/octet-stream",
        detected_mime_type=validated.detected_mime_type,
        file_size_bytes=validated.file_size_bytes,
        storage_path=validated.storage_path,
        sha256_checksum=validated.sha256_checksum,
        extraction_status="uploaded",
        uploaded_by_id=current_user.id,
        organization_id=current_user.organization_id,
    )
    db.add(doc)
    db.flush()

    record_audit_log(
        db=db,
        actor_id=current_user.id,
        actor_name=current_user.email,
        organization_id=current_user.organization_id,
        action="DOCUMENT_UPLOADED",
        entity_type="Document",
        entity_id=str(doc.id),
        details=(
            f"Uploaded {normalized_cat} '{validated.original_filename}' "
            f"({validated.detected_mime_type}, {validated.file_size_bytes} bytes)"
        ),
    )
    db.commit()
    db.refresh(doc)
    return DocumentOut.model_validate(doc)


@router.post("/upload-batch", response_model=BatchUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_documents_batch(
    category: DocumentCategory = Form("UNKNOWN"),
    files: list[UploadFile] = File(...),
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> BatchUploadResponse:
    """Upload multiple documents in a single request with per-file validation."""
    normalized_cat = normalize_category(category)
    created: list[DocumentOut] = []

    for upload in files:
        validated = await validate_and_store_upload(upload)
        doc = Document(
            category=normalized_cat,
            original_filename=validated.original_filename,
            stored_filename=validated.stored_filename,
            content_type=upload.content_type or "application/octet-stream",
            detected_mime_type=validated.detected_mime_type,
            file_size_bytes=validated.file_size_bytes,
            storage_path=validated.storage_path,
            sha256_checksum=validated.sha256_checksum,
            extraction_status="uploaded",
            uploaded_by_id=current_user.id,
            organization_id=current_user.organization_id,
        )
        db.add(doc)
        db.flush()
        record_audit_log(
            db=db,
            actor_id=current_user.id,
            actor_name=current_user.email,
            organization_id=current_user.organization_id,
            action="DOCUMENT_UPLOADED",
            entity_type="Document",
            entity_id=str(doc.id),
            details=f"Batch uploaded {normalized_cat} '{validated.original_filename}'",
        )
        created.append(DocumentOut.model_validate(doc))

    db.commit()
    return BatchUploadResponse(uploaded_count=len(created), documents=created)


@router.post("/{document_id}/process", response_model=DocumentExtractionOut)
async def process_document(
    document_id: UUID,
    force: bool = Query(False),
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> DocumentExtractionOut:
    """Run OCR/PDF extraction, classification, and schema validation for a document."""
    doc = _get_org_document(db, document_id, current_user)
    extraction = await run_in_threadpool(process_document_pipeline, db, doc, force)
    return DocumentExtractionOut.model_validate(extraction)


@router.get("", response_model=list[DocumentOut])
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentOut]:
    """List uploaded documents scoped to the authenticated user's organization."""
    query = select(Document).order_by(Document.created_at.desc())
    if current_user.organization_id is not None:
        query = query.where(Document.organization_id == current_user.organization_id)
    docs = db.scalars(query).all()
    return [DocumentOut.model_validate(doc) for doc in docs]


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    """Get document metadata and extraction summary."""
    doc = _get_org_document(db, document_id, current_user)
    return DocumentDetailOut.model_validate(doc)


@router.get("/{document_id}/extraction", response_model=DocumentExtractionOut)
def get_document_extraction(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentExtractionOut:
    """Retrieve structured extraction payload, confidence, and validation warnings."""
    doc = _get_org_document(db, document_id, current_user)
    if doc.extraction is None:
        raise AppError(
            "Document has not been processed yet.",
            status_code=404,
            code="EXTRACTION_NOT_FOUND",
        )
    return DocumentExtractionOut.model_validate(doc.extraction)


@router.patch("/{document_id}/extraction", response_model=DocumentExtractionOut)
def correct_document_extraction(
    document_id: UUID,
    payload: ExtractionCorrectionRequest,
    current_user: User = Depends(require_roles("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT")),
    db: Session = Depends(get_db),
) -> DocumentExtractionOut:
    """Apply manual human corrections while preserving original extraction and audit trail."""
    doc = _get_org_document(db, document_id, current_user)
    if doc.extraction is None:
        raise AppError("Document extraction not found", status_code=404, code="NOT_FOUND")

    extraction = doc.extraction
    if extraction.original_extracted_data is None:
        extraction.original_extracted_data = dict(extraction.extracted_data)

    doc_type = str(
        payload.extracted_data.get("document_type") or extraction.detected_category
    )
    validated_data, uncertain_fields, validation_errors = validate_extraction_payload(
        document_type=doc_type,
        raw_payload=payload.extracted_data,
    )

    reviewer_identity = current_user.email
    extraction.extracted_data = validated_data
    extraction.uncertain_fields = uncertain_fields
    extraction.validation_errors = validation_errors
    extraction.corrected_by = reviewer_identity
    extraction.corrected_at = datetime.now(timezone.utc)
    extraction.processing_status = "corrected" if not validation_errors else "needs_review"
    doc.extraction_status = extraction.processing_status

    record_audit_log(
        db=db,
        actor_id=current_user.id,
        actor_name=reviewer_identity,
        organization_id=current_user.organization_id,
        action="EXTRACTION_CORRECTED",
        entity_type="DocumentExtraction",
        entity_id=str(extraction.id),
        details=f"Manual correction by {reviewer_identity}; remaining errors={len(validation_errors)}",
    )
    db.commit()
    db.refresh(extraction)
    return DocumentExtractionOut.model_validate(extraction)


@router.get("/{document_id}/status", response_model=DocumentStatusOut)
def get_document_status(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentStatusOut:
    """Retrieve lightweight processing status for polling or UI updates."""
    doc = _get_org_document(db, document_id, current_user)
    return DocumentStatusOut(
        document_id=doc.id,
        extraction_status=doc.extraction_status,
        processing_status=doc.extraction.processing_status if doc.extraction else None,
        detected_category=doc.extraction.detected_category if doc.extraction else None,
        processing_duration_ms=(
            doc.extraction.processing_duration_ms if doc.extraction else None
        ),
        updated_at=doc.updated_at,
    )
