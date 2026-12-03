from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

DocumentCategory = Literal[
    "PO",
    "GRN",
    "INVOICE",
    "PURCHASE_ORDER",
    "GOODS_RECEIPT_NOTE",
    "SUPPLIER_INVOICE",
    "UNKNOWN",
]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: str
    original_filename: str
    stored_filename: str
    content_type: str
    detected_mime_type: str | None = None
    file_size_bytes: int
    sha256_checksum: str
    extraction_status: str
    created_at: datetime
    updated_at: datetime


class DocumentExtractionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    detected_category: str
    processing_status: str
    extraction_provider: str
    model_identifier: str | None = None
    processing_duration_ms: int
    confidence_score: Decimal | None = None
    extracted_data: dict[str, Any]
    original_extracted_data: dict[str, Any] | None = None
    uncertain_fields: list[str] = Field(default_factory=list)
    validation_errors: list[str] = Field(default_factory=list)
    corrected_by: str | None = None
    corrected_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentDetailOut(DocumentOut):
    extraction: DocumentExtractionOut | None = None


class DocumentStatusOut(BaseModel):
    document_id: UUID
    extraction_status: str
    processing_status: str | None = None
    detected_category: str | None = None
    processing_duration_ms: int | None = None
    updated_at: datetime


class ExtractionCorrectionRequest(BaseModel):
    corrected_by: str = Field(..., min_length=1, max_length=255)
    extracted_data: dict[str, Any]


class BatchUploadResponse(BaseModel):
    uploaded_count: int
    documents: list[DocumentOut]
