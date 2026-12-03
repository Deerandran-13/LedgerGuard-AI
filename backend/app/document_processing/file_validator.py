import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from app.core.config import get_settings
from app.core.exceptions import AppError

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")

CATEGORY_ALIASES: dict[str, str] = {
    "PO": "PURCHASE_ORDER",
    "PURCHASE_ORDER": "PURCHASE_ORDER",
    "GRN": "GOODS_RECEIPT_NOTE",
    "GOODS_RECEIPT_NOTE": "GOODS_RECEIPT_NOTE",
    "INVOICE": "SUPPLIER_INVOICE",
    "SUPPLIER_INVOICE": "SUPPLIER_INVOICE",
    "UNKNOWN": "UNKNOWN",
}

SUPPORTED_UPLOAD_EXTENSIONS = ("pdf", "png", "jpg", "jpeg")


@dataclass(frozen=True)
class ValidatedUpload:
    original_filename: str
    stored_filename: str
    detected_mime_type: str
    extension: str
    file_size_bytes: int
    storage_path: str
    sha256_checksum: str


def normalize_category(raw_category: str) -> str:
    """Normalize Day 1 and Day 2 document category names."""
    key = raw_category.strip().upper()
    if key not in CATEGORY_ALIASES:
        raise AppError(
            f"Invalid document category '{raw_category}'.",
            status_code=422,
            code="INVALID_CATEGORY",
        )
    return CATEGORY_ALIASES[key]


def sanitize_server_filename(filename: str) -> str:
    """Strip directory components and unsafe characters to prevent path traversal."""
    base_name = Path(filename).name.strip()
    if not base_name:
        raise AppError(
            "Uploaded file must have a valid filename",
            status_code=400,
            code="INVALID_FILENAME",
        )
    cleaned = SAFE_FILENAME_RE.sub("_", base_name)
    if cleaned.startswith("."):
        cleaned = f"doc{cleaned}"
    return cleaned[:200]


def detect_mime_from_signature(content: bytes, ext: str) -> str:
    """Validate file magic bytes independent of client-supplied MIME type or filename."""
    header = content[:1024]
    if ext == "pdf":
        if b"%PDF-" not in header:
            raise AppError(
                "Malformed PDF: missing %PDF- file signature.",
                status_code=400,
                code="MALFORMED_FILE",
            )
        return "application/pdf"
    if ext == "png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AppError(
                "Malformed PNG: invalid PNG signature.",
                status_code=400,
                code="MALFORMED_FILE",
            )
        return "image/png"
    if ext in {"jpg", "jpeg"}:
        if not content.startswith(b"\xff\xd8\xff"):
            raise AppError(
                "Malformed JPEG: invalid JPEG signature.",
                status_code=400,
                code="MALFORMED_FILE",
            )
        return "image/jpeg"
    raise AppError(
        f"Unsupported file extension '.{ext}'.",
        status_code=400,
        code="UNSUPPORTED_FILE_TYPE",
    )


async def validate_and_store_upload(file: UploadFile) -> ValidatedUpload:
    """Stream-check size, validate signature, and store file under a server-generated UUID name."""
    settings = get_settings()
    original_filename = sanitize_server_filename(file.filename or "")
    ext = Path(original_filename).suffix.lower().lstrip(".")
    if not ext or ext not in SUPPORTED_UPLOAD_EXTENSIONS:
        raise AppError(
            f"Unsupported file type '.{ext}'. Allowed: {', '.join(SUPPORTED_UPLOAD_EXTENSIONS)}",
            status_code=400,
            code="UNSUPPORTED_FILE_TYPE",
        )

    # Read in chunks up to max_upload_size_bytes + 1 to avoid unbounded memory allocation
    max_bytes = settings.max_upload_size_bytes
    chunks: list[bytes] = []
    total_size = 0
    chunk_size = 1024 * 1024  # 1 MB

    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise AppError(
                f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB",
                status_code=413,
                code="FILE_TOO_LARGE",
            )
        chunks.append(chunk)

    if total_size == 0:
        raise AppError("Uploaded file is empty", status_code=400, code="EMPTY_FILE")

    content = b"".join(chunks)
    detected_mime = detect_mime_from_signature(content, ext)
    sha256_checksum = hashlib.sha256(content).hexdigest()
    stored_filename = f"{uuid.uuid4().hex}.{ext}"

    upload_root = settings.UPLOAD_DIR.resolve()
    upload_root.mkdir(parents=True, exist_ok=True)
    target_path = (upload_root / stored_filename).resolve()

    if not str(target_path).startswith(str(upload_root)):
        raise AppError("Invalid storage path", status_code=400, code="PATH_TRAVERSAL_BLOCKED")

    target_path.write_bytes(content)
    return ValidatedUpload(
        original_filename=original_filename,
        stored_filename=stored_filename,
        detected_mime_type=detected_mime,
        extension=ext,
        file_size_bytes=total_size,
        storage_path=str(target_path),
        sha256_checksum=sha256_checksum,
    )
