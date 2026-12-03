"""Supplementary Gemini Risk Explanation Engine.

Strictly read-only explanation layer:
- Consumes deterministic three-way reconciliation facts.
- Never modifies outcomes, amounts, GST, quantities, or supplier identity.
- Never sends sensitive supplier PII/GSTINs unnecessarily.
- Validates responses against a strict Pydantic schema.
- Falls back cleanly to a deterministic explanation when Gemini is unavailable.
"""

import json
import time
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class GeminiNarrativeSchema(BaseModel):
    summary: str
    matched_successfully: list[str] = Field(default_factory=list)
    discrepancy_explanations: list[str] = Field(default_factory=list)
    manual_verification_steps: list[str] = Field(default_factory=list)


class RiskExplanationResult(BaseModel):
    summary: str
    matched_successfully: list[str] = Field(default_factory=list)
    discrepancy_explanations: list[str] = Field(default_factory=list)
    manual_verification_steps: list[str] = Field(default_factory=list)
    provider: str
    model_identifier: str | None = None
    duration_ms: int = 0
    status: str  # "generated" | "fallback"
    error: str | None = None


def _build_deterministic_fallback(
    outcome: str,
    line_item_matches: list[dict[str, Any]],
    findings: list[dict[str, Any]],
    error_reason: str | None = None,
) -> RiskExplanationResult:
    """Produce a clear, fact-grounded explanation without external LLM calls."""
    matched = [
        f"{m.get('invoice_description') or 'Line item'} matched ({m.get('match_method')})"
        for m in line_item_matches
        if m.get("status") in {"MATCHED", "MATCHED_WITH_TOLERANCE"}
    ]
    discrepancy_lines = [str(f.get("explanation") or "") for f in findings if f.get("explanation")]
    steps: list[str] = []
    if findings:
        steps.append("Verify the flagged PO, GRN, and Supplier Invoice figures before approval.")
    if any(f.get("category") == "uncertain_semantic_match" for f in findings):
        steps.append("Confirm whether AI-suggested product descriptions represent the same item.")
    if any(f.get("category") == "duplicate_invoice" for f in findings):
        steps.append("Check prior payment/invoice records for potential duplicate submission.")
    if not steps:
        steps.append("All deterministic checks passed; ready for human review sign-off.")

    summary = (
        f"Reconciliation outcome is {outcome} with {len(findings)} discrepancy finding(s)."
        if findings
        else f"Reconciliation outcome is {outcome}. All quantities, prices, and taxes match."
    )

    return RiskExplanationResult(
        summary=summary,
        matched_successfully=matched,
        discrepancy_explanations=discrepancy_lines,
        manual_verification_steps=steps,
        provider="DETERMINISTIC_FALLBACK",
        model_identifier=None,
        duration_ms=1,
        status="fallback",
        error=error_reason,
    )


def generate_risk_explanation(
    outcome: str,
    po_total: str,
    invoice_total: str,
    discrepancy_amount: str,
    line_item_matches: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> RiskExplanationResult:
    """Generate a structured risk explanation using Gemini API or safe deterministic fallback."""
    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        return _build_deterministic_fallback(
            outcome=outcome,
            line_item_matches=line_item_matches,
            findings=findings,
            error_reason="GEMINI_API_KEY not configured; using deterministic fallback.",
        )

    # Sanitize payload: omit supplier GSTIN/PII, send only anonymized reconciliation facts
    fact_payload = {
        "outcome": outcome,
        "po_total_inr": po_total,
        "invoice_total_inr": invoice_total,
        "discrepancy_amount_inr": discrepancy_amount,
        "line_items": [
            {
                "status": m.get("status"),
                "match_method": m.get("match_method"),
                "po_qty": m.get("po_quantity"),
                "grn_qty": m.get("grn_quantity"),
                "invoice_qty": m.get("invoice_quantity"),
                "po_unit_price": m.get("po_unit_price"),
                "invoice_unit_price": m.get("invoice_unit_price"),
                "po_gst_rate": m.get("po_gst_rate"),
                "invoice_gst_rate": m.get("invoice_gst_rate"),
            }
            for m in line_item_matches
        ],
        "findings": [
            {
                "category": f.get("category"),
                "severity": f.get("severity"),
                "field": f.get("field_name"),
                "expected": f.get("expected_value"),
                "actual": f.get("actual_value"),
                "variance": str(f.get("variance_amount")),
                "detail": f.get("explanation"),
            }
            for f in findings
        ],
    }

    prompt = (
        "You are a financial audit assistant for Indian MSMEs. "
        "Explain ONLY the deterministic reconciliation facts provided below. "
        "Do NOT invent numbers, do NOT declare confirmed fraud, and do NOT approve or reject payment.\n\n"
        f"FACTS_JSON:\n{json.dumps(fact_payload)}"
    )

    started = time.perf_counter()
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=int(settings.GEMINI_TIMEOUT_S * 1000)),
        )
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=GeminiNarrativeSchema,
                temperature=0.1,
            ),
        )
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        parsed = GeminiNarrativeSchema.model_validate_json(response.text or "{}")
        return RiskExplanationResult(
            summary=parsed.summary,
            matched_successfully=parsed.matched_successfully,
            discrepancy_explanations=parsed.discrepancy_explanations,
            manual_verification_steps=parsed.manual_verification_steps,
            provider="GEMINI_API",
            model_identifier=settings.GEMINI_MODEL,
            duration_ms=duration_ms,
            status="generated",
            error=None,
        )
    except Exception as exc:
        duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        logger.warning("Gemini explanation fallback triggered: %s", type(exc).__name__)
        fallback = _build_deterministic_fallback(
            outcome=outcome,
            line_item_matches=line_item_matches,
            findings=findings,
            error_reason=f"Gemini unavailable ({type(exc).__name__}); deterministic fallback used.",
        )
        fallback.duration_ms = duration_ms
        return fallback
