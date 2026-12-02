from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.extractor import DocumentExtractorService
from app.db.models import Document
from app.db.session import get_db
from app.schemas.document import DocumentCategory, DocumentOut
from app.services.audit_service import record_audit_log
from app.utils.file_security import save_validated_upload

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    category: DocumentCategory = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> DocumentOut:
    """Validate, securely store, and register a PO, GRN, or GST Invoice document."""
    (
        original_filename,
        stored_filename,
        file_size_bytes,
        storage_path,
        sha256_checksum,
    ) = await save_validated_upload(file)

    extractor = DocumentExtractorService()
    extraction_preview = extractor.extract(text=original_filename, document_type=category)
    extraction_status = (
        "mock_extracted" if extraction_preview.get("adapter") == "MOCK_SIE" else "queued"
    )

    doc = Document(
        category=category,
        original_filename=original_filename,
        stored_filename=stored_filename,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=file_size_bytes,
        storage_path=storage_path,
        sha256_checksum=sha256_checksum,
        extraction_status=extraction_status,
    )
    db.add(doc)
    db.flush()

    record_audit_log(
        db=db,
        action="DOCUMENT_UPLOADED",
        entity_type="Document",
        entity_id=str(doc.id),
        details=f"Uploaded {category} document '{original_filename}' ({file_size_bytes} bytes)",
    )
    db.commit()
    db.refresh(doc)
    return DocumentOut.model_validate(doc)


@router.get("", response_model=list[DocumentOut])
def list_documents(db: Session = Depends(get_db)) -> list[DocumentOut]:
    """List uploaded documents ordered by most recent first."""
    docs = db.scalars(select(Document).order_by(Document.created_at.desc())).all()
    return [DocumentOut.model_validate(doc) for doc in docs]
