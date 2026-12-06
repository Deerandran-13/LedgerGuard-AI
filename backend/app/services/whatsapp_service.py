"""Official Meta WhatsApp Business Cloud API adapter with SSRF & HMAC security."""

import hashlib
import hmac
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.schemas.agent_channel import WhatsAppStatusOut

logger = get_logger(__name__)

ALLOWED_MEDIA_HOSTS = ("graph.facebook.com", "lookaside.fbsbx.com")
ALLOWED_WHATSAPP_MIMES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "audio/ogg",
    "audio/mpeg",
    "audio/wav",
    "audio/mp4",
    "audio/webm",
}


def get_whatsapp_status() -> WhatsAppStatusOut:
    """Return honest configuration status without exposing any credential values."""
    s = get_settings()
    missing: list[str] = []
    if not s.WHATSAPP_ACCESS_TOKEN:
        missing.append("WHATSAPP_ACCESS_TOKEN")
    if not s.WHATSAPP_PHONE_NUMBER_ID:
        missing.append("WHATSAPP_PHONE_NUMBER_ID")
    if not s.WHATSAPP_VERIFY_TOKEN:
        missing.append("WHATSAPP_VERIFY_TOKEN")
    if not s.WHATSAPP_APP_SECRET:
        missing.append("WHATSAPP_APP_SECRET")
    configured = len(missing) == 0
    return WhatsAppStatusOut(
        configured=configured,
        mode="production" if configured else "mock_unconfigured",
        api_version=s.WHATSAPP_API_VERSION,
        webhook_verify_configured=bool(s.WHATSAPP_VERIFY_TOKEN),
        signature_verification_configured=bool(s.WHATSAPP_APP_SECRET),
        missing_env_vars=missing,
    )


def verify_webhook_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Verify Meta X-Hub-Signature-256 HMAC-SHA256 header."""
    s = get_settings()
    if not s.WHATSAPP_APP_SECRET:
        return False
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(
        s.WHATSAPP_APP_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def _is_allowed_media_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return any(host == h or host.endswith(f".{h}") for h in ALLOWED_MEDIA_HOSTS)


def download_whatsapp_media(media_id: str) -> tuple[bytes, str, str]:
    """Securely download WhatsApp media via official Graph API with SSRF & size checks."""
    s = get_settings()
    if not s.WHATSAPP_ACCESS_TOKEN:
        raise AppError(
            "WHATSAPP_ACCESS_TOKEN is not configured.",
            status_code=503,
            code="WHATSAPP_NOT_CONFIGURED",
        )
    if not media_id.isalnum() and not all(c.isalnum() or c in "-_" for c in media_id):
        raise AppError("Invalid WhatsApp media ID.", status_code=400, code="INVALID_MEDIA_ID")

    headers = {"Authorization": f"Bearer {s.WHATSAPP_ACCESS_TOKEN}"}
    meta_url = f"https://graph.facebook.com/{s.WHATSAPP_API_VERSION}/{media_id}"
    with httpx.Client(timeout=20.0) as client:
        meta_resp = client.get(meta_url, headers=headers)
        meta_resp.raise_for_status()
        meta = meta_resp.json()
        media_url = str(meta.get("url") or "")
        mime_type = str(meta.get("mime_type") or "application/octet-stream").split(";")[0].strip()

        if not _is_allowed_media_url(media_url):
            raise AppError("Blocked unsafe WhatsApp media download URL.", status_code=400, code="SSRF_BLOCKED")
        if mime_type not in ALLOWED_WHATSAPP_MIMES:
            raise AppError(f"Unsupported WhatsApp media MIME type: {mime_type}", status_code=400, code="UNSUPPORTED_MEDIA_TYPE")

        bin_resp = client.get(media_url, headers=headers)
        bin_resp.raise_for_status()
        data = bin_resp.content
        if len(data) > s.AUDIO_MAX_SIZE_MB * 1024 * 1024:
            raise AppError("WhatsApp media exceeds maximum allowed size.", status_code=413, code="FILE_TOO_LARGE")

        ext = mime_type.split("/")[-1].replace("jpeg", "jpg")
        return data, mime_type, f"wa_{media_id}.{ext}"


def send_whatsapp_text(to_phone: str, message_text: str) -> dict[str, Any]:
    """Send a guarded text message via official WhatsApp Cloud API or report unconfigured."""
    s = get_settings()
    if not s.WHATSAPP_ACCESS_TOKEN or not s.WHATSAPP_PHONE_NUMBER_ID:
        return {
            "sent": False,
            "mode": "mock_unconfigured",
            "reason": "WhatsApp credentials not configured; message recorded locally.",
        }

    url = f"https://graph.facebook.com/{s.WHATSAPP_API_VERSION}/{s.WHATSAPP_PHONE_NUMBER_ID}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": message_text},
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {s.WHATSAPP_ACCESS_TOKEN}"},
                json=payload,
            )
            resp.raise_for_status()
            return {
                "sent": True,
                "mode": "production",
                "http_status": resp.status_code,
                "response": resp.json(),
            }
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        meta_err: dict[str, Any] = {}
        try:
            meta_err = (exc.response.json() or {}).get("error") or {}
        except Exception:
            meta_err = {}
        if code == 401:
            category = "EXPIRED_OR_INVALID_TOKEN"
        elif code == 403:
            category = "PERMISSION_DENIED"
        elif code == 429:
            category = "RATE_LIMITED"
        elif code == 400:
            category = "INVALID_RECIPIENT_OR_PAYLOAD"
        else:
            category = f"META_HTTP_{code}"
        logger.warning("WhatsApp outbound send failed: status=%s category=%s", code, category)
        return {
            "sent": False,
            "mode": "error",
            "http_status": code,
            "error_category": category,
            "meta_error_code": meta_err.get("code"),
            "reason": str(meta_err.get("message") or f"Meta API returned HTTP {code}"),
        }
    except httpx.TimeoutException:
        logger.warning("WhatsApp outbound send timed out")
        return {"sent": False, "mode": "error", "error_category": "TIMEOUT", "reason": "Meta API request timed out."}
    except Exception as exc:
        logger.warning("WhatsApp outbound send failed: %s", type(exc).__name__)
        return {"sent": False, "mode": "error", "error_category": type(exc).__name__, "reason": type(exc).__name__}
