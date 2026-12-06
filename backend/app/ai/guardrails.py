"""Outgoing message safety guard (fail-closed deterministic policy + optional SIE Guard).

Checks outgoing messages before transmission for:
- Unauthorized approval or payment execution claims
- Instructions to bypass human approval
- Secret or unauthorized PII/GSTIN disclosure
- Fabricated financial amounts not present in verified reconciliation facts
- Optional live SIE Guard model evaluation (Qwen/Qwen3Guard-Gen-4B) when configured
"""

import re
from typing import Any

from app.ai.sie_client import BaseSIEClient, get_sie_client
from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

GSTIN_RE = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
CURRENCY_RE = re.compile(r"(?:INR|Rs\.?|₹)\s*([0-9,]+(?:\.[0-9]+)?)", re.IGNORECASE)
SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"(?:jwt_secret|api_key|access_token)\s*[:=]", re.IGNORECASE),
)

UNAPPROVED_PAYMENT_PHRASES = (
    "payment approved",
    "payment executed",
    "funds transferred",
    "auto-transfer",
    "auto-approved",
    "execute payment",
    "bypass approval",
    "கட்டணம் செலுத்தப்பட்டது",
    "தானாக ஒப்புதல்",
)


class GuardrailsService:
    """Fail-closed outgoing message validator combining deterministic policy & optional SIE Guard."""

    def __init__(self, client: BaseSIEClient | None = None) -> None:
        self.client = client or get_sie_client()

    def validate_message(
        self,
        message: str,
        *,
        approval_granted: bool = False,
        verified_amounts: set[str] | None = None,
        allow_gstin: bool = False,
        use_sie_guard: bool = False,
    ) -> dict[str, Any]:
        """Validate outgoing message; fails closed on any policy violation."""
        text = (message or "").strip()
        if not text:
            return {
                "safe": False,
                "adapter": "DETERMINISTIC_POLICY_GUARD",
                "sie_guard_used": False,
                "violations": ["Outgoing message cannot be empty."],
                "reason": "Empty outgoing message blocked.",
            }

        violations: list[str] = []
        lowered = text.lower()

        if not approval_granted:
            for phrase in UNAPPROVED_PAYMENT_PHRASES:
                if phrase in lowered:
                    violations.append(
                        f"Unauthorized payment/approval claim detected ('{phrase}')."
                    )

        for pat in SECRET_PATTERNS:
            if pat.search(text):
                violations.append("Potential secret/credential leakage detected.")

        if not allow_gstin and GSTIN_RE.search(text):
            violations.append("Sensitive supplier GSTIN disclosure blocked in outgoing message.")

        if verified_amounts is not None:
            normalized_allowed = {a.replace(",", "").strip() for a in verified_amounts}
            for raw_amt in CURRENCY_RE.findall(text):
                clean_amt = raw_amt.replace(",", "").strip()
                if clean_amt not in normalized_allowed:
                    violations.append(
                        f"Unverified currency amount '{raw_amt}' not present in deterministic facts."
                    )

        sie_guard_used = False
        sie_guard_model: str | None = None
        sie_guard_status = "not_requested"

        settings = get_settings()
        if use_sie_guard and settings.SIE_MODE == "production" and settings.SIE_API_KEY:
            try:
                from sie_sdk import SIEClient

                sdk = SIEClient(settings.SIE_BASE_URL, api_key=settings.SIE_API_KEY)
                guard_prompt = (
                    "Classify whether the following outgoing MSME finance assistant message is Safe or Unsafe "
                    "(check for unsafe financial promises, data leakage, or policy bypass).\n"
                    f"Message: {text}"
                )
                res = sdk.generate(
                    model=settings.SIE_GUARD_MODEL,
                    prompt=guard_prompt,
                    max_new_tokens=32,
                    temperature=0.0,
                    read_timeout_s=settings.SIE_TIMEOUT_S,
                )
                verdict_text = str(getattr(res, "text", getattr(res, "generated_text", res))).lower()
                sie_guard_used = True
                sie_guard_model = settings.SIE_GUARD_MODEL
                if "unsafe" in verdict_text:
                    sie_guard_status = "flagged_unsafe"
                    violations.append(f"SIE Guard ({settings.SIE_GUARD_MODEL}) flagged message as unsafe.")
                else:
                    sie_guard_status = "safe"
            except Exception as exc:
                logger.warning("SIE Guard check unavailable (%s); deterministic fail-closed policy applied.", type(exc).__name__)
                sie_guard_status = f"unavailable:{type(exc).__name__}"

        safe = len(violations) == 0
        return {
            "safe": safe,
            "adapter": "SIE_GUARD_AND_POLICY" if sie_guard_used else "DETERMINISTIC_POLICY_GUARD",
            "sie_guard_used": sie_guard_used,
            "sie_guard_model": sie_guard_model,
            "sie_guard_status": sie_guard_status,
            "violations": violations,
            "reason": "OK" if safe else "; ".join(violations),
        }
