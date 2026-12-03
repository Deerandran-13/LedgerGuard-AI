from dataclasses import dataclass

from app.core.logging import get_logger

logger = get_logger(__name__)

_OCR_ENGINE = None
_OCR_INIT_ATTEMPTED = False


@dataclass
class OCRResult:
    text: str
    confidence: float | None
    engine_name: str
    error: str | None = None


def _get_ocr_engine():
    """Lazy-load RapidOCR once per process to avoid repeated model initialization."""
    global _OCR_ENGINE, _OCR_INIT_ATTEMPTED
    if _OCR_INIT_ATTEMPTED:
        return _OCR_ENGINE
    _OCR_INIT_ATTEMPTED = True
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]

        _OCR_ENGINE = RapidOCR()
    except Exception as exc:
        logger.warning("RapidOCR unavailable: %s", exc)
        _OCR_ENGINE = None
    return _OCR_ENGINE


def run_ocr_on_image_bytes(image_bytes: bytes) -> OCRResult:
    """Run OCR on preprocessed PNG bytes. Never fabricates text or confidence."""
    engine = _get_ocr_engine()
    if engine is None:
        return OCRResult(
            text="",
            confidence=None,
            engine_name="unavailable",
            error="No local OCR engine (rapidocr-onnxruntime) is installed.",
        )

    try:
        result, _ = engine(image_bytes)
        if not result:
            return OCRResult(
                text="",
                confidence=None,
                engine_name="rapidocr_onnxruntime",
                error="OCR detected no readable text in image.",
            )
        lines: list[str] = []
        scores: list[float] = []
        for item in result:
            # RapidOCR item format: [box, text, confidence]
            if len(item) >= 3:
                lines.append(str(item[1]))
                try:
                    scores.append(float(item[2]))
                except (TypeError, ValueError):
                    pass
        avg_conf = round(sum(scores) / len(scores), 4) if scores else None
        return OCRResult(
            text="\n".join(lines),
            confidence=avg_conf,
            engine_name="rapidocr_onnxruntime",
        )
    except Exception as exc:
        logger.error("OCR execution failed: %s", exc)
        return OCRResult(
            text="",
            confidence=None,
            engine_name="rapidocr_onnxruntime",
            error=f"OCR failed: {exc}",
        )
