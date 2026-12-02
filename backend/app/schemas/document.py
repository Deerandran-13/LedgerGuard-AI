from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

DocumentCategory = Literal["PO", "GRN", "INVOICE"]


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: str
    original_filename: str
    stored_filename: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    extraction_status: str
    created_at: datetime
    updated_at: datetime
