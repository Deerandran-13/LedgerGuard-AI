from typing import Any

from app.ai.sie_client import BaseSIEClient, get_sie_client


class DocumentClassifierService:
    """Classifies uploaded financial documents and discrepancy risk categories."""

    DEFAULT_LABELS = ["PO", "GRN", "INVOICE"]

    def __init__(self, client: BaseSIEClient | None = None) -> None:
        self.client = client or get_sie_client()

    def classify_document(self, text: str, labels: list[str] | None = None) -> dict[str, Any]:
        return self.client.classify(text=text, labels=labels or self.DEFAULT_LABELS)
