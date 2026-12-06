from decimal import Decimal
import types as pytypes
import sys
from unittest.mock import MagicMock

from app.ai.gemini_explainer import generate_risk_explanation
from app.ai.sie_client import MockSIEClient
from app.core.config import get_settings
from app.engines.three_way_matcher import reconcile_three_way


class _WorkingMockSIE(MockSIEClient):
    provider_name = "MOCK_SIE_TEST"
    embed_model = "Snowflake/snowflake-arctic-embed-l-v2.0"
    rerank_model = "Qwen/Qwen3-Reranker-0.6B"

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        vecs: list[list[float]] = []
        for t in texts:
            tl = t.lower()
            if "steel" in tl or "rod" in tl or "shaft" in tl:
                vecs.append([0.9, 0.1, 0.0])
            else:
                vecs.append([0.1, 0.9, 0.0])
        return vecs

    def rerank(
        self, query: str, documents: list[str], model: str | None = None
    ) -> list[tuple[int, float]]:
        return [(0, 0.92)] if documents else []


class _FailingSIE(MockSIEClient):
    provider_name = "FAILING_SIE_TEST"
    embed_model = "Snowflake/snowflake-arctic-embed-l-v2.0"
    rerank_model = "Qwen/Qwen3-Reranker-0.6B"

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        raise RuntimeError("Simulated SIE timeout / rate limit / 402 credits error")

    def rerank(
        self, query: str, documents: list[str], model: str | None = None
    ) -> list[tuple[int, float]]:
        raise RuntimeError("Simulated SIE reranker unavailable")


def _sample_docs() -> tuple[dict, dict, dict]:
    po = {
        "document_type": "PO",
        "supplier": {"name": "Bharat Precision", "gstin": "27AABCB1234F1Z5"},
        "purchase_order": {"po_number": "PO-AI-1"},
        "items": [
            {
                "description": "Alloy Steel Threaded Rod M12",
                "hsn_sac_code": "7318",
                "quantity": "10",
                "unit": "PCS",
                "unit_price": "500.00",
                "gst_rate": "18",
                "total": "5900.00",
            }
        ],
        "totals": {"subtotal": "5000.00", "total_tax": "900.00", "grand_total": "5900.00"},
    }
    grn = {
        "document_type": "GRN",
        "supplier": {"name": "Bharat Precision", "gstin": "27AABCB1234F1Z5"},
        "purchase_order": {"po_number": "PO-AI-1"},
        "items": [
            {
                "description": "Alloy Steel Threaded Rod M12",
                "hsn_sac_code": "7318",
                "received_quantity": "10",
                "accepted_quantity": "10",
                "unit": "PCS",
            }
        ],
    }
    inv = {
        "document_type": "INVOICE",
        "supplier": {"name": "Bharat Precision", "gstin": "27AABCB1234F1Z5"},
        "invoice": {"invoice_number": "INV-AI-1", "purchase_order_number": "PO-AI-1"},
        "items": [
            {
                "description": "High-Tensile Steel Shaft M12",
                "hsn_sac_code": "7318",
                "quantity": "10",
                "unit": "PCS",
                "unit_price": "550.00",
                "gst_rate": "18",
                "total": "6490.00",
            }
        ],
        "totals": {"subtotal": "5500.00", "total_tax": "990.00", "grand_total": "6490.00"},
    }
    return po, grn, inv


def test_sie_semantic_matching_and_failure_resilience() -> None:
    po, grn, inv = _sample_docs()

    # Working SIE matches semantic descriptions while Python Decimal still flags price mismatch
    res_ok = reconcile_three_way(po, grn, inv, sie_client=_WorkingMockSIE(), use_sie=True)
    assert res_ok.outcome == "MISMATCHED"
    assert res_ok.discrepancy_amount == Decimal("590.00")
    assert any(f.category == "price_mismatch" for f in res_ok.findings)

    # Failing SIE (timeout / rate-limit / credits) falls back cleanly without crashing
    res_fail = reconcile_three_way(po, grn, inv, sie_client=_FailingSIE(), use_sie=True)
    assert res_fail.outcome == "MISMATCHED"
    assert res_fail.discrepancy_amount == Decimal("590.00")


def test_gemini_reliability_fallbacks_and_no_gstin_or_secret_leak(monkeypatch) -> None:
    settings = get_settings()
    orig_key = settings.GEMINI_API_KEY
    po, grn, inv = _sample_docs()
    recon = reconcile_three_way(po, grn, inv, use_sie=False)
    findings_dicts = [
        {
            "category": f.category,
            "severity": f.severity,
            "field_name": f.field_name,
            "expected_value": f.expected_value,
            "actual_value": f.actual_value,
            "variance_amount": str(f.variance_amount),
            "explanation": f.explanation,
        }
        for f in recon.findings
    ]

    try:
        # 1. Missing API key -> deterministic fallback
        settings.GEMINI_API_KEY = None
        fb_missing = generate_risk_explanation(
            outcome=recon.outcome,
            po_total=str(recon.po_total_amount),
            invoice_total=str(recon.invoice_total_amount),
            discrepancy_amount=str(recon.discrepancy_amount),
            line_item_matches=recon.line_item_matches,
            findings=findings_dicts,
        )
        assert fb_missing.status == "fallback"
        assert fb_missing.provider == "DETERMINISTIC_FALLBACK"

        # 2. Valid Gemini response + verify prompt omits GSTIN & secret
        settings.GEMINI_API_KEY = "dummy-test-key"
        captured_prompts: list[str] = []

        class _MockModels:
            def generate_content(self, model: str, contents: str, config: object) -> object:
                captured_prompts.append(contents)
                resp = MagicMock()
                resp.text = (
                    '{"summary":"Unit price variance of Rs 500 detected.",'
                    '"matched_successfully":[],'
                    '"discrepancy_explanations":["Invoice unit price 550 exceeds PO 500."],'
                    '"manual_verification_steps":["Confirm rate amendment with procurement."]}'
                )
                return resp

        class _MockClient:
            def __init__(self, **kwargs):
                self.models = _MockModels()

        fake_types = pytypes.SimpleNamespace(
            HttpOptions=lambda **kw: kw,
            GenerateContentConfig=lambda **kw: kw,
        )
        fake_genai = pytypes.SimpleNamespace(Client=_MockClient, types=fake_types)
        fake_google = pytypes.SimpleNamespace(genai=fake_genai)
        monkeypatch.setitem(sys.modules, "google", fake_google)
        monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

        gen_ok = generate_risk_explanation(
            outcome=recon.outcome,
            po_total=str(recon.po_total_amount),
            invoice_total=str(recon.invoice_total_amount),
            discrepancy_amount=str(recon.discrepancy_amount),
            line_item_matches=recon.line_item_matches,
            findings=findings_dicts,
        )
        assert gen_ok.status == "generated"
        assert gen_ok.provider == "GEMINI_API"
        assert len(captured_prompts) == 1
        assert "27AABCB1234F1Z5" not in captured_prompts[0]
        assert "dummy-test-key" not in captured_prompts[0]

        # 3. Malformed JSON from Gemini -> deterministic fallback
        class _BadJsonModels:
            def generate_content(self, **kwargs) -> object:
                resp = MagicMock()
                resp.text = "NOT_VALID_JSON"
                return resp

        fake_genai.Client = lambda **kw: pytypes.SimpleNamespace(models=_BadJsonModels())
        fb_malformed = generate_risk_explanation(
            outcome=recon.outcome,
            po_total=str(recon.po_total_amount),
            invoice_total=str(recon.invoice_total_amount),
            discrepancy_amount=str(recon.discrepancy_amount),
            line_item_matches=recon.line_item_matches,
            findings=findings_dicts,
        )
        assert fb_malformed.status == "fallback"

        # 4. Critical invariant: deterministic financial facts never depend on Gemini
        recon_again = reconcile_three_way(po, grn, inv, use_sie=False)
        assert recon_again.outcome == recon.outcome
        assert recon_again.po_total_amount == recon.po_total_amount
        assert recon_again.invoice_total_amount == recon.invoice_total_amount
        assert recon_again.discrepancy_amount == recon.discrepancy_amount
        assert [f.category for f in recon_again.findings] == [f.category for f in recon.findings]
    finally:
        settings.GEMINI_API_KEY = orig_key
