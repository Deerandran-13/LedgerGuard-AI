import hashlib
import re
import uuid
from pathlib import Path

from fastapi import UploadFile

from app.core.config import get_settings
from app.core.exceptions import AppError

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters to prevent path traversal."""
    base_name = Path(filename).name.strip()
    if not base_name:
        raise AppError("Uploaded file must have a valid filename", status_code=400, code="INVALID_FILENAME")
    cleaned = SAFE_FILENAME_RE.sub("_", base_name)
    if cleaned.startswith("."):
        cleaned = f"file{cleaned}"
    return cleaned[:200]


def validate_extension(filename: str) -> str:
    """Validate that the file extension is in the allowed whitelist."""
    settings = get_settings()
    ext = Path(filename).suffix.lower().lstrip(".")
    if not ext or ext not in settings.ALLOWED_EXTENSIONS:
        allowed = ", ".join(settings.ALLOWED_EXTENSIONS)
        raise AppError(
            f"Unsupported file type '.{ext}'. Allowed extensions: {allowed}",
            status_code=400,
            code="UNSUPPORTED_FILE_TYPE",
        )
    return ext


async def save_validated_upload(file: UploadFile) -> tuple[str, str, int, str, str]:
    """Validate, hash, and store an uploaded file safely inside UPLOAD_DIR.

    Returns:
        (original_filename, stored_filename, file_size_bytes, storage_path, sha256_checksum)
    """
    settings = get_settings()
    original_filename = sanitize_filename(file.filename or "")
    ext = validate_extension(original_filename)

    content = await file.read()
    file_size = len(content)
    if file_size == 0:
        raise AppError("Uploaded file is empty", status_code=400, code="EMPTY_FILE")
    if file_size > settings.max_upload_size_bytes:
        raise AppError(
            f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB",
            status_code=413,
            code="FILE_TOO_LARGE",
        )

    sha256_checksum = hashlib.sha256(content).hexdigest()
    stored_filename = f"{uuid.uuid4().hex}.{ext}"

    upload_root = settings.UPLOAD_DIR.resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    target_path = (upload_root / stored_filename).resolve()

    # Defense-in-depth path traversal check
    if not str(target_path).startswith(str(upload_root)):
        raise AppError("Invalid storage path", status_code=400, code="PATH_TRAVERSAL_BLOCKED")

    target_path.write_bytes(content)
    return original_filename, stored_filename, file_size, str(target_path), sha256_checksum
