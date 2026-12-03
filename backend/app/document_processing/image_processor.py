from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.exceptions import AppError


def preprocess_image_bytes(raw_bytes: bytes) -> bytes:
    """Validate, auto-orient via EXIF, and normalize an image to RGB PNG bytes for OCR.

    Upscales only very small images (< 600px wide) to avoid blurring crisp text.
    Original file bytes on disk remain untouched.
    """
    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            img.verify()
        with Image.open(BytesIO(raw_bytes)) as img:
            oriented = ImageOps.exif_transpose(img).convert("RGB")
            width, height = oriented.size
            if width < 600:
                scale = 2
                oriented = oriented.resize((width * scale, height * scale), Image.Resampling.BICUBIC)
            buf = BytesIO()
            oriented.save(buf, format="PNG")
            return buf.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise AppError(
            f"Malformed or unreadable image file: {exc}",
            status_code=400,
            code="MALFORMED_IMAGE",
        ) from exc


def load_and_preprocess_image(file_path: Path) -> bytes:
    """Load an image file from disk and preprocess it for OCR."""
    return preprocess_image_bytes(file_path.read_bytes())
