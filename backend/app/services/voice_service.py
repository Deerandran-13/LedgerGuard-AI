"""Voice / audio validation and Tamil/English transcription adapter."""

from dataclasses import dataclass
from decimal import Decimal
import hashlib
from pathlib import Path
import uuid

from fastapi import UploadFile

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.utils.file_security import sanitize_filename

logger = get_logger(__name__)


@dataclass
class ValidatedAudioFile:
    original_filename: str
    stored_filename: str
    mime_type: str
    file_size_bytes: int
    storage_path: str
    sha256_checksum: str
    content: bytes


@dataclass
class TranscriptionResult:
    transcript: str
    language: str  # "en" | "ta"
    confidence: Decimal
    provider: str
    status: str  # "completed" | "uncertain"
    error: str | None = None


AUDIO_MIME_MAP = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "m4a": "audio/mp4",
    "webm": "audio/webm",
}


async def validate_and_store_audio(file: UploadFile) -> ValidatedAudioFile:
    """Validate audio extension, size, and store securely inside UPLOAD_DIR/audio."""
    settings = get_settings()
    original_name = sanitize_filename(file.filename or "voice_note.wav")
    ext = Path(original_name).suffix.lower().lstrip(".")
    if ext not in settings.ALLOWED_AUDIO_EXTENSIONS:
        allowed = ", ".join(settings.ALLOWED_AUDIO_EXTENSIONS)
        raise AppError(
            f"Unsupported audio format '.{ext}'. Allowed: {allowed}",
            status_code=400,
            code="UNSUPPORTED_AUDIO_TYPE",
        )

    content = await file.read()
    size = len(content)
    if size == 0:
        raise AppError("Uploaded audio file is empty.", status_code=400, code="EMPTY_FILE")
    if size > settings.AUDIO_MAX_SIZE_MB * 1024 * 1024:
        raise AppError(
            f"Audio file exceeds {settings.AUDIO_MAX_SIZE_MB} MB limit.",
            status_code=413,
            code="FILE_TOO_LARGE",
        )

    checksum = hashlib.sha256(content).hexdigest()
    stored_name = f"{uuid.uuid4().hex}.{ext}"
    audio_dir = (settings.UPLOAD_DIR / "audio").resolve()
    audio_dir.mkdir(parents=True, exist_ok=True)
    target = (audio_dir / stored_name).resolve()
    if not str(target).startswith(str(audio_dir)):
        raise AppError("Invalid audio storage path.", status_code=400, code="PATH_TRAVERSAL_BLOCKED")
    target.write_bytes(content)

    mime = file.content_type or AUDIO_MIME_MAP.get(ext, "audio/wav")
    return ValidatedAudioFile(
        original_filename=original_name,
        stored_filename=stored_name,
        mime_type=mime,
        file_size_bytes=size,
        storage_path=str(target),
        sha256_checksum=checksum,
        content=content,
    )


def transcribe_audio_bytes(
    audio_bytes: bytes,
    mime_type: str,
    language_hint: str = "auto",
) -> TranscriptionResult:
    """Transcribe English or Tamil audio using Gemini multimodal API or safe fallback."""
    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        return TranscriptionResult(
            transcript="",
            language="ta" if language_hint == "ta" else "en",
            confidence=Decimal("0.00"),
            provider="UNCONFIGURED_AUDIO_FALLBACK",
            status="uncertain",
            error="GEMINI_API_KEY not configured for audio transcription.",
        )

    try:
        from google import genai
        from google.genai import types
        import json

        prompt = (
            "Transcribe this business audio verbatim in its spoken language (English or Tamil). "
            "Do NOT translate Tamil into English or alter numbers, GSTINs, invoice numbers, or amounts. "
            'Return strict JSON: {"transcript": "...", "language": "en" or "ta", "confidence": 0.0 to 1.0}.'
        )
        client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=int(settings.GEMINI_TIMEOUT_S * 1000)),
        )
        resp = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                prompt,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.0,
            ),
        )
        parsed = json.loads(resp.text or "{}")
        transcript = str(parsed.get("transcript") or "").strip()
        lang = "ta" if parsed.get("language") == "ta" else ("ta" if language_hint == "ta" else "en")
        conf = Decimal(str(parsed.get("confidence", "0.75"))).quantize(Decimal("0.0001"))
        status = "completed" if transcript and conf >= Decimal("0.55") else "uncertain"
        return TranscriptionResult(
            transcript=transcript,
            language=lang,
            confidence=conf,
            provider="GEMINI_MULTIMODAL_AUDIO",
            status=status,
        )
    except Exception as exc:
        logger.warning("Audio transcription fallback triggered: %s", type(exc).__name__)
        return TranscriptionResult(
            transcript="",
            language="ta" if language_hint == "ta" else "en",
            confidence=Decimal("0.00"),
            provider="AUDIO_ERROR_FALLBACK",
            status="uncertain",
            error=f"Transcription unavailable ({type(exc).__name__}).",
        )
