"""Superlinked Inference Engine (SIE) client abstraction.

Supports two strictly separated modes via SIE_MODE:
- mock: MockSIEClient — local development & testing adapter without SIE credentials.
- production: ProductionSIEClient — connects to SIE Serverless via the official
  `sie-sdk` (`SIEClient("https://api.superlinked.com", api_key=...)`).
"""

import re
import time
from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger(__name__)

GSTIN_PATTERN = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
INVOICE_NO_PATTERN = re.compile(
    r"(?:invoice\s*(?:no|number|#)\s*[:\-]?\s*)([A-Za-z0-9/\-]+)", re.IGNORECASE
)
PO_NO_PATTERN = re.compile(
    r"(?:(?:purchase\s*order|po)\s*(?:no|number|#)\s*[:\-]?\s*)([A-Za-z0-9/\-]+)",
    re.IGNORECASE,
)
GRN_NO_PATTERN = re.compile(
    r"(?:(?:grn|goods\s*receipt)\s*(?:no|number|#)\s*[:\-]?\s*)([A-Za-z0-9/\-]+)",
    re.IGNORECASE,
)
DATE_PATTERN = re.compile(
    r"(?:invoice\s*date|order\s*date|receipt\s*date|date)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})",
    re.IGNORECASE,
)
DUE_DATE_PATTERN = re.compile(
    r"(?:due\s*date)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})",
    re.IGNORECASE,
)
SUPPLIER_PATTERN = re.compile(
    r"(?:supplier|vendor|seller|from)\s*[:\-]\s*([^\n\r]+)", re.IGNORECASE
)


def _normalize_date(raw: str | None) -> str | None:
    if not raw:
        return None
    raw = raw.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _extract_decimal(text: str, label_pattern: str, allow_signed: bool = False) -> str | None:
    sign_part = r"[-+]?\s*" if allow_signed else ""
    match = re.search(
        rf"(?<![A-Za-z0-9\-])(?:{label_pattern})\s*(?:[:=]\s*|\s+)(?:INR|Rs\.?|₹)?\s*({sign_part}(?:[0-9,]+\.\d{{1,2}}|[0-9,]+))(?![A-Za-z0-9\-])",
        text,
        re.IGNORECASE,
    )
    if not match:
        return None
    raw = match.group(1).replace(",", "").replace(" ", "")
    try:
        return str(Decimal(raw).quantize(Decimal("0.01")))
    except InvalidOperation:
        return None


class SIEAccessBlockedError(AppError):
    """Raised when production SIE mode is missing credentials or account access."""

    def __init__(
        self,
        message: str = (
            "SIE production mode requires a valid SIE_API_KEY. "
            "Set SIE_API_KEY in backend environment or use SIE_MODE=mock for local development."
        ),
        status_code: int = 503,
        code: str = "SIE_ACCESS_BLOCKED",
    ):
        super().__init__(message=message, status_code=status_code, code=code)


class BaseSIEClient(ABC):
    """Abstract interface for Superlinked Inference Engine operations."""

    is_mock: bool = False
    provider_name: str = "sie"
    model_identifier: str | None = None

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
    provider_name: str = "MOCK_SIE"
    model_identifier: str | None = "local-regex-parser-v1"

    def extract_structured(self, text: str, document_type: str) -> dict[str, Any]:
        gstin_match = GSTIN_PATTERN.search(text.upper())
        supplier_match = SUPPLIER_PATTERN.search(text)
        gstin = gstin_match.group(1) if gstin_match else None
        supplier_name = supplier_match.group(1).strip() if supplier_match else None

        if document_type == "PURCHASE_ORDER":
            po_match = PO_NO_PATTERN.search(text)
            date_match = DATE_PATTERN.search(text)
            return {
                "adapter": "MOCK_SIE",
                "document_type": "PURCHASE_ORDER",
                "supplier": {"name": supplier_name, "gstin": gstin, "address": None},
                "purchase_order": {
                    "po_number": po_match.group(1).strip() if po_match else None,
                    "order_date": _normalize_date(date_match.group(1)) if date_match else None,
                    "delivery_date": None,
                    "currency": "INR",
                },
                "items": [],
                "totals": {
                    "subtotal": _extract_decimal(text, r"subtotal|taxable\s*amount"),
                    "total_discount": _extract_decimal(text, r"discount"),
                    "total_tax": _extract_decimal(text, r"total\s*tax|gst\s*amount"),
                    "round_off": _extract_decimal(text, r"round\s*off"),
                    "grand_total": _extract_decimal(text, r"grand\s*total|total\s*amount"),
                },
                "extraction_metadata": {
                    "confidence": None,
                    "uncertain_fields": [],
                    "source_pages": [],
                },
            }

        if document_type == "GOODS_RECEIPT_NOTE":
            grn_match = GRN_NO_PATTERN.search(text)
            po_match = PO_NO_PATTERN.search(text)
            date_match = DATE_PATTERN.search(text)
            return {
                "adapter": "MOCK_SIE",
                "document_type": "GOODS_RECEIPT_NOTE",
                "supplier": {"name": supplier_name, "gstin": gstin, "address": None},
                "goods_receipt": {
                    "grn_number": grn_match.group(1).strip() if grn_match else None,
                    "receipt_date": _normalize_date(date_match.group(1)) if date_match else None,
                    "purchase_order_number": po_match.group(1).strip() if po_match else None,
                },
                "items": [],
                "extraction_metadata": {
                    "confidence": None,
                    "uncertain_fields": [],
                    "source_pages": [],
                },
            }

        inv_match = INVOICE_NO_PATTERN.search(text)
        po_match = PO_NO_PATTERN.search(text)
        date_match = DATE_PATTERN.search(text)
        due_match = DUE_DATE_PATTERN.search(text)

        subtotal = _extract_decimal(text, r"subtotal|sub\s*total|taxable\s*(?:value|amount)")
        cgst = _extract_decimal(text, r"cgst(?:\s*@\s*\d+(?:\.\d+)?%)?")
        sgst = _extract_decimal(text, r"sgst(?:\s*@\s*\d+(?:\.\d+)?%)?")
        igst = _extract_decimal(text, r"igst(?:\s*@\s*\d+(?:\.\d+)?%)?")
        total_tax = _extract_decimal(text, r"total\s*(?:gst|tax)")
        if total_tax is None and any(v is not None for v in (cgst, sgst, igst)):
            tax_sum = sum(Decimal(v) for v in (cgst, sgst, igst) if v is not None)
            total_tax = str(tax_sum.quantize(Decimal("0.01")))

        return {
            "adapter": "MOCK_SIE",
            "document_type": "SUPPLIER_INVOICE",
            "supplier": {"name": supplier_name, "gstin": gstin, "address": None},
            "invoice": {
                "invoice_number": inv_match.group(1).strip() if inv_match else None,
                "invoice_date": _normalize_date(date_match.group(1)) if date_match else None,
                "due_date": _normalize_date(due_match.group(1)) if due_match else None,
                "purchase_order_number": po_match.group(1).strip() if po_match else None,
                "currency": "INR",
            },
            "items": [],
            "totals": {
                "subtotal": subtotal,
                "total_discount": _extract_decimal(text, r"total\s*discount|discount"),
                "cgst": cgst,
                "sgst": sgst,
                "igst": igst,
                "total_tax": total_tax,
                "round_off": _extract_decimal(text, r"round\s*off", allow_signed=True),
                "grand_total": _extract_decimal(
                    text, r"grand\s*total|invoice\s*total|total\s*payable|net\s*payable"
                ),
            },
            "extraction_metadata": {
                "confidence": None,
                "uncertain_fields": [],
                "source_pages": [],
            },
        }

    def embed(self, texts: list[str]) -> list[list[float]]:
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
        chosen = labels[0] if labels else "UNKNOWN"
        for label in labels:
            if label.lower() in lowered:
                chosen = label
                break
        return {
            "adapter": "MOCK_SIE",
            "label": chosen,
            "confidence": None,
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
    """Production SIE Serverless adapter backed by the official `sie-sdk`."""

    is_mock: bool = False
    provider_name: str = "SIE_SERVERLESS"

    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.superlinked.com",
        timeout_s: float = 30.0,
        embed_model: str = "Snowflake/snowflake-arctic-embed-l-v2.0",
        rerank_model: str = "Qwen/Qwen3-Reranker-0.6B",
        extract_model: str = "urchade/gliner_multi-v2.1",
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.timeout_s = timeout_s
        self.embed_model = embed_model
        self.rerank_model = rerank_model
        self.extract_model = extract_model
        self.model_identifier = embed_model
        self._sdk_client = None

    def _get_sdk_client(self):
        if not self.api_key:
            raise SIEAccessBlockedError()
        if self._sdk_client is None:
            from sie_sdk import SIEClient

            self._sdk_client = SIEClient(
                self.base_url,
                api_key=self.api_key,
                timeout_s=self.timeout_s,
            )
        return self._sdk_client

    def _handle_sdk_error(self, exc: Exception, operation: str) -> None:
        from sie_sdk import (
            AccountInactiveError,
            AccountStateUnavailableError,
            GatedModelError,
            InsufficientCreditsError,
            ModelLoadFailedError,
            ModelLoadingError,
            RateLimitError,
            RequestError,
            SIEConnectionError,
            SIEError,
            ServerError,
            SpendLimitError,
        )

        if isinstance(exc, (AccountInactiveError, AccountStateUnavailableError)):
            raise AppError(
                f"SIE account inactive or unavailable during {operation}.",
                status_code=403,
                code="SIE_ACCOUNT_RESTRICTED",
            ) from exc
        if isinstance(exc, (InsufficientCreditsError, SpendLimitError)):
            raise AppError(
                f"SIE insufficient credits or spend limit reached during {operation}.",
                status_code=402,
                code="SIE_INSUFFICIENT_CREDITS",
            ) from exc
        if isinstance(exc, RateLimitError):
            raise AppError(
                f"SIE rate limit exceeded during {operation}.",
                status_code=429,
                code="SIE_RATE_LIMITED",
            ) from exc
        if isinstance(exc, (GatedModelError, ModelLoadFailedError, ModelLoadingError)):
            raise AppError(
                f"SIE model unavailable during {operation}: {exc}",
                status_code=503,
                code="SIE_MODEL_UNAVAILABLE",
            ) from exc
        if isinstance(exc, (SIEConnectionError, TimeoutError)):
            raise AppError(
                f"SIE connection or timeout error during {operation}.",
                status_code=504,
                code="SIE_TIMEOUT",
            ) from exc
        if isinstance(exc, RequestError):
            raise AppError(
                f"SIE rejected request during {operation} (check API key or parameters).",
                status_code=400,
                code="SIE_REQUEST_ERROR",
            ) from exc
        if isinstance(exc, (ServerError, SIEError)):
            raise AppError(
                f"SIE server error during {operation}.",
                status_code=502,
                code="SIE_SERVER_ERROR",
            ) from exc
        raise AppError(
            f"Unexpected SIE error during {operation}: {exc}",
            status_code=502,
            code="SIE_UNKNOWN_ERROR",
        ) from exc

    @staticmethod
    def _get_attr_or_key(obj: Any, key: str, default: Any = None) -> Any:
        if isinstance(obj, dict):
            return obj.get(key, default)
        return getattr(obj, key, default)

    @classmethod
    def _extract_request_id(cls, result: Any) -> str | None:
        req = cls._get_attr_or_key(result, "request")
        if req is None:
            return None
        return cls._get_attr_or_key(req, "id") or cls._get_attr_or_key(req, "request_id")

    def embed(self, texts: list[str]) -> list[list[float]]:
        from sie_sdk.types import Item

        client = self._get_sdk_client()
        started = time.perf_counter()
        try:
            items = [Item(text=t) for t in texts]
            result = client.encode(self.embed_model, items)
            results = result if isinstance(result, list) else [result]
            duration_ms = max(1, int((time.perf_counter() - started) * 1000))
            req_id = self._extract_request_id(results[0]) if results else None
            logger.info(
                "SIE encode succeeded",
                extra={
                    "extra_data": {
                        "model": self.embed_model,
                        "request_id": req_id,
                        "duration_ms": duration_ms,
                        "item_count": len(texts),
                    }
                },
            )
            vectors: list[list[float]] = []
            for entry in results:
                dense = entry["dense"] if isinstance(entry, dict) else getattr(entry, "dense", None)
                vectors.append(dense.tolist() if hasattr(dense, "tolist") else list(dense or []))
            return vectors
        except Exception as exc:
            self._handle_sdk_error(exc, "encode")
            return []

    def rerank(self, query: str, candidates: list[str], top_k: int = 5) -> list[dict[str, Any]]:
        from sie_sdk.types import Item

        client = self._get_sdk_client()
        started = time.perf_counter()
        try:
            res = client.score(
                self.rerank_model,
                Item(text=query),
                [Item(text=c) for c in candidates],
            )
            duration_ms = max(1, int((time.perf_counter() - started) * 1000))
            req_id = self._extract_request_id(res)
            logger.info(
                "SIE score succeeded",
                extra={
                    "extra_data": {
                        "model": self.rerank_model,
                        "request_id": req_id,
                        "duration_ms": duration_ms,
                    }
                },
            )
            ranked = []
            for entry in getattr(res, "scores", []):
                idx = getattr(entry, "index", 0)
                score = float(getattr(entry, "score", 0.0))
                ranked.append(
                    {
                        "index": idx,
                        "text": candidates[idx] if 0 <= idx < len(candidates) else "",
                        "score": score,
                        "model": self.rerank_model,
                        "request_id": req_id,
                    }
                )
            ranked.sort(key=lambda x: x["score"], reverse=True)
            return ranked[:top_k]
        except Exception as exc:
            self._handle_sdk_error(exc, "score")
            return []

    def classify(self, text: str, labels: list[str]) -> dict[str, Any]:
        from sie_sdk.types import Item

        client = self._get_sdk_client()
        started = time.perf_counter()
        try:
            res = client.extract(self.extract_model, Item(text=text), labels=labels)
            item_res = res[0] if isinstance(res, list) else res
            duration_ms = max(1, int((time.perf_counter() - started) * 1000))
            req_id = self._extract_request_id(item_res)
            classifications = getattr(item_res, "classifications", []) or []
            top = classifications[0] if classifications else None
            return {
                "adapter": "SIE_SERVERLESS",
                "model": self.extract_model,
                "request_id": req_id,
                "duration_ms": duration_ms,
                "label": getattr(top, "label", labels[0] if labels else "UNKNOWN"),
                "confidence": getattr(top, "score", None),
            }
        except Exception as exc:
            self._handle_sdk_error(exc, "extract_classify")
            return {}

    def extract_structured(self, text: str, document_type: str) -> dict[str, Any]:
        """Run SIE GLiNER entity extraction and hybrid-merge with deterministic Python parsing."""
        from sie_sdk.types import Item

        client = self._get_sdk_client()
        started = time.perf_counter()
        labels = [
            "supplier_name",
            "gstin",
            "invoice_number",
            "invoice_date",
            "purchase_order_number",
            "grn_number",
            "product_description",
            "quantity",
            "total_amount",
        ]
        label_stop_words = {
            "gstin",
            "invoice date",
            "invoice no",
            "invoice number",
            "po number",
            "grand total",
            "subtotal",
            "supplier",
            "vendor",
        }
        try:
            res = client.extract(self.extract_model, Item(text=text[:4000]), labels=labels)
            item_res = res[0] if isinstance(res, list) else res
            duration_ms = max(1, int((time.perf_counter() - started) * 1000))
            req_id = self._extract_request_id(item_res)
            raw_entities = self._get_attr_or_key(item_res, "entities", []) or []

            logger.info(
                "SIE extract succeeded",
                extra={
                    "extra_data": {
                        "model": self.extract_model,
                        "request_id": req_id,
                        "duration_ms": duration_ms,
                        "entity_count": len(raw_entities),
                    }
                },
            )

            # Deterministic Python parse (never invents missing values)
            merged = MockSIEClient().extract_structured(text=text, document_type=document_type)
            merged["adapter"] = "SIE_SERVERLESS"

            sie_entities: list[dict[str, Any]] = []
            best_by_label: dict[str, dict[str, Any]] = {}
            for ent in raw_entities:
                ent_label = str(self._get_attr_or_key(ent, "label", "")).strip()
                ent_text = str(self._get_attr_or_key(ent, "text", "")).strip()
                ent_score = self._get_attr_or_key(ent, "score")
                if not ent_text or ent_text.lower() in label_stop_words:
                    continue
                record = {
                    "label": ent_label,
                    "text": ent_text,
                    "score": round(float(ent_score), 4) if ent_score is not None else None,
                }
                sie_entities.append(record)
                prev = best_by_label.get(ent_label)
                if prev is None or (record["score"] or 0.0) > (prev["score"] or 0.0):
                    best_by_label[ent_label] = record

            conflicts: list[dict[str, Any]] = []

            def _merge_field(section: str, key: str, sie_label: str, validator=None) -> None:
                cand = best_by_label.get(sie_label)
                if not cand:
                    return
                sie_val = cand["text"]
                if validator and not validator(sie_val):
                    return
                target = merged.setdefault(section, {})
                det_val = target.get(key)
                if det_val is None:
                    target[key] = sie_val
                elif str(det_val).strip().lower() != sie_val.strip().lower():
                    conflicts.append(
                        {
                            "field": f"{section}.{key}",
                            "deterministic": det_val,
                            "sie": sie_val,
                            "sie_score": cand["score"],
                        }
                    )

            _merge_field("supplier", "name", "supplier_name")
            _merge_field(
                "supplier",
                "gstin",
                "gstin",
                validator=lambda v: bool(GSTIN_PATTERN.fullmatch(v.upper())),
            )
            if document_type == "SUPPLIER_INVOICE":
                _merge_field("invoice", "invoice_number", "invoice_number")
                _merge_field(
                    "invoice",
                    "invoice_date",
                    "invoice_date",
                    validator=lambda v: _normalize_date(v) is not None,
                )
                _merge_field("invoice", "purchase_order_number", "purchase_order_number")
            elif document_type == "PURCHASE_ORDER":
                _merge_field("purchase_order", "po_number", "purchase_order_number")
            elif document_type == "GOODS_RECEIPT_NOTE":
                _merge_field("goods_receipt", "grn_number", "grn_number")

            meta = merged.setdefault("extraction_metadata", {})
            meta["sie_request_id"] = req_id
            meta["sie_model"] = self.extract_model
            meta["sie_entities"] = sie_entities
            meta["conflicts"] = conflicts
            return merged
        except Exception as exc:
            self._handle_sdk_error(exc, "extract_structured")
            return {}

    def check_guardrails(self, message: str) -> dict[str, Any]:
        # Deterministic financial safety guardrail: SIE never approves payments autonomously
        blocked_terms = ("execute payment", "auto-transfer", "bypass approval")
        flagged = any(term in message.lower() for term in blocked_terms)
        return {
            "adapter": "SIE_SERVERLESS",
            "safe": not flagged,
            "reason": "Blocked autonomous payment instruction" if flagged else "OK",
        }

    def list_models(self) -> list[dict[str, Any]]:
        client = self._get_sdk_client()
        try:
            models = client.list_models()
            return [
                {
                    "id": getattr(m, "id", getattr(m, "name", str(m))),
                    "task": getattr(m, "task", None),
                }
                for m in models
            ]
        except Exception as exc:
            self._handle_sdk_error(exc, "list_models")
            return []


@lru_cache
def get_sie_client() -> BaseSIEClient:
    """Return the configured SIE client adapter based on SIE_MODE."""
    settings = get_settings()
    if settings.SIE_MODE == "production":
        return ProductionSIEClient(
            api_key=settings.SIE_API_KEY,
            base_url=settings.SIE_BASE_URL,
            timeout_s=settings.SIE_TIMEOUT_S,
            embed_model=settings.SIE_EMBED_MODEL,
            rerank_model=settings.SIE_RERANK_MODEL,
            extract_model=settings.SIE_EXTRACT_MODEL,
        )
    return MockSIEClient()
