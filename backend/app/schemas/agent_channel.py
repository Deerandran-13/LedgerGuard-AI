from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class NormalizedLineItem(BaseModel):
    description: str | None = None
    hsn_sac_code: str | None = None
    quantity: Decimal | None = None
    unit: str | None = None
    unit_price: Decimal | None = None
    taxable_value: Decimal | None = None
    gst_rate: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    line_total: Decimal | None = None


class NormalizedBusinessPayload(BaseModel):
    """Common normalized representation across Text, Voice, WhatsApp, and Paper channels."""

    organization_name: str | None = None
    supplier_name: str | None = None
    supplier_gstin: str | None = None
    po_number: str | None = None
    grn_number: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    document_type: str = "SUPPLIER_INVOICE"
    items: list[NormalizedLineItem] = Field(default_factory=list)
    subtotal: Decimal | None = None
    total_tax: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    grand_total: Decimal | None = None
    source_channel: Literal["web_text", "voice", "whatsapp", "document"] = "web_text"
    original_language: Literal["en", "ta"] = "en"
    extraction_confidence: Decimal = Decimal("0.00")
    source_reference: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    uncertain_fields: list[str] = Field(default_factory=list)


class AgentTextIntakeRequest(BaseModel):
    text: str = Field(..., min_length=2, max_length=10000)
    channel: Literal["web_text", "whatsapp"] = "web_text"
    preferred_language: Literal["en", "ta", "auto"] = "auto"
    external_contact_id: str | None = None
    conversation_id: UUID | None = None
    po_document_id: UUID | None = None
    grn_document_id: UUID | None = None


class ClarificationAnswerRequest(BaseModel):
    answer_text: str = Field(..., min_length=1, max_length=2000)
    preferred_language: Literal["en", "ta", "auto"] = "auto"


class PendingClarificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    field_name: str
    reason: str
    question_en: str
    question_ta: str
    question_sent: str
    status: str
    answer_text: str | None = None
    validated_value: str | None = None
    answered_by: str | None = None
    answered_at: datetime | None = None
    created_at: datetime


class AgentMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    direction: str
    channel: str
    input_format: str
    language: str
    raw_text: str | None = None
    transcript: str | None = None
    transcription_confidence: Decimal | None = None
    media_filename: str | None = None
    media_mime_type: str | None = None
    guard_passed: bool | None = None
    guard_details: dict[str, Any] | None = None
    created_at: datetime


class AgentConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    channel: str
    external_contact_id: str | None = None
    preferred_language: str
    status: str
    linked_document_id: UUID | None = None
    linked_reconciliation_id: UUID | None = None
    normalized_payload: dict[str, Any]
    last_guard_decision: dict[str, Any] | None = None
    messages: list[AgentMessageOut] = Field(default_factory=list)
    clarifications: list[PendingClarificationOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class WhatsAppStatusOut(BaseModel):
    configured: bool
    mode: str  # "production" | "mock_unconfigured"
    api_version: str
    webhook_verify_configured: bool
    signature_verification_configured: bool
    missing_env_vars: list[str] = Field(default_factory=list)
