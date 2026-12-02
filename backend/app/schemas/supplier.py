from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    gstin: str
    pan: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    is_verified: bool
    created_at: datetime
    updated_at: datetime
