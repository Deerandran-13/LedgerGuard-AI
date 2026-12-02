"""Superlinked Inference Engine (SIE) client abstraction.

IMPORTANT ACCOUNT STATUS:
Superlinked signup verification is currently rejected for this developer account.
Live SIE API calls are NOT implemented or faked. This module strictly separates:
- MockSIEClient: clearly labelled local development & testing adapter.
- ProductionSIEClient: placeholder adapter to be wired to the official SIE SDK
  once account access and credentials are granted.
"""

from abc import ABC, abstractmethod
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import AppError


class SIEAccessBlockedError(AppError):
    """Raised when production SIE mode is selected without verified account access."""

    def __init__(
        self,
        message: str = (
            "SIE production mode is unavailable: Superlinked signup verification "
            "is currently rejected for this developer account. Set SIE_MODE=mock "
            "for local development."
        ),
    ):
        super().__init__(message=message, status_code=503, code="SIE_ACCESS_BLOCKED")


class BaseSIEClient(ABC):
    """Abstract interface for Superlinked Inference Engine operations."""

    is_mock: bool = False

    @abstractmethod
    def extract_structured(self, text: str, document_type: str) -> dict[str, Any]:
        """Extract structured financial fields from document text."""

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Generate semantic embeddings for text inputs."""

    @abstractmethod
    def rerank(self, query: str, candidates: list[str], top_k: int = 5) -> list[dict[str, Any]]:
        """Rerank candidate product/line-item descriptions."""

    @abstractmethod
    def classify(self, text: str, labels: list[str]) -> dict[str, Any]:
        """Classify a document or risk signal into predefined labels."""

    @abstractmethod
    def check_guardrails(self, message: str) -> dict[str, Any]:
        """Validate outgoing AI explanation against financial safety guardrails."""


class MockSIEClient(BaseSIEClient):
    """Local development mock adapter for testing without SIE credentials."""

    is_mock: bool = True

    def extract_structured(self, text: str, document_type: str) -> dict[str, Any]:
        return {
            "adapter": "MOCK_SIE",
            "document_type": document_type,
            "extracted_fields": {},
            "note": "Local mock extraction; live SIE account access pending.",
            "input_length": len(text),
        }

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Deterministic 8-dim mock vector based on normalized character sums for testing.
        vectors: list[list[float]] = []
        for item in texts:
            seed = sum(ord(ch) for ch in item) % 97
            vectors.append([round(((seed + idx * 7) % 100) / 100.0, 4) for idx in range(8)])
        return vectors

    def rerank(self, query: str, candidates: list[str], top_k: int = 5) -> list[dict[str, Any]]:
        query_tokens = set(query.lower().split())
        scored = []
        for idx, candidate in enumerate(candidates):
            cand_tokens = set(candidate.lower().split())
            overlap = len(query_tokens & cand_tokens)
            score = round(overlap / max(len(query_tokens), 1), 4)
            scored.append({"index": idx, "text": candidate, "score": score, "adapter": "MOCK_SIE"})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def classify(self, text: str, labels: list[str]) -> dict[str, Any]:
        lowered = text.lower()
        chosen = labels[0] if labels else "unknown"
        for label in labels:
            if label.lower() in lowered:
                chosen = label
                break
        return {
            "adapter": "MOCK_SIE",
            "label": chosen,
            "confidence": 0.5,
            "note": "Local mock classification; live SIE account access pending.",
        }

    def check_guardrails(self, message: str) -> dict[str, Any]:
        blocked_terms = ("execute payment", "auto-transfer", "bypass approval")
        flagged = any(term in message.lower() for term in blocked_terms)
        return {
            "adapter": "MOCK_SIE",
            "safe": not flagged,
            "reason": "Blocked autonomous payment instruction" if flagged else "OK",
        }


class ProductionSIEClient(BaseSIEClient):
    """Production SIE adapter (awaiting Superlinked account verification)."""

    is_mock: bool = False

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def _require_access(self) -> None:
        if not self.api_key:
            raise SIEAccessBlockedError()
        raise SIEAccessBlockedError(
            "Production SIE SDK integration is not activated yet: Superlinked signup "
            "verification is pending for this developer account."
        )

    def extract_structured(self, text: str, document_type: str) -> dict[str, Any]:
        self._require_access()
        return {}

    def embed(self, texts: list[str]) -> list[list[float]]:
        self._require_access()
        return []

    def rerank(self, query: str, candidates: list[str], top_k: int = 5) -> list[dict[str, Any]]:
        self._require_access()
        return []

    def classify(self, text: str, labels: list[str]) -> dict[str, Any]:
        self._require_access()
        return {}

    def check_guardrails(self, message: str) -> dict[str, Any]:
        self._require_access()
        return {}


@lru_cache
def get_sie_client() -> BaseSIEClient:
    """Return the configured SIE client adapter based on SIE_MODE."""
    settings = get_settings()
    if settings.SIE_MODE == "production":
        return ProductionSIEClient(api_key=settings.SIE_API_KEY)
    return MockSIEClient()
