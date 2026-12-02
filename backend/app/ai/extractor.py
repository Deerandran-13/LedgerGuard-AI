from typing import Any

from app.ai.sie_client import BaseSIEClient, get_sie_client


class DocumentExtractorService:
    """Extracts structured financial data from PO, GRN, and GST Invoice documents."""

    def __init__(self, client: BaseSIEClient | None = None) -> None:
        self.client = client or get_sie_client()

    def extract(self, text: str, document_type: str) -> dict[str, Any]:
        return self.client.extract_structured(text=text, document_type=document_type)
