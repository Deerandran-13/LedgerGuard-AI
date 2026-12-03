from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import AppError


@dataclass
class PDFPageContent:
    page_number: int
    text: str
    is_scanned: bool
    image_bytes: bytes | None = None


def extract_pdf_pages(file_path: Path, max_pages: int = 25) -> list[PDFPageContent]:
    """Extract selectable text per page from a PDF; render scanned pages to PNG for OCR."""
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise AppError(
            "PyMuPDF is not installed for PDF processing.",
            status_code=500,
            code="PDF_ENGINE_MISSING",
        ) from exc

    pages: list[PDFPageContent] = []
    try:
        with fitz.open(str(file_path)) as doc:
            if doc.is_encrypted:
                raise AppError(
                    "Encrypted/password-protected PDFs are not supported.",
                    status_code=400,
                    code="ENCRYPTED_PDF",
                )
            page_count = min(len(doc), max_pages)
            if page_count == 0:
                raise AppError("PDF contains zero pages.", status_code=400, code="EMPTY_PDF")

            for idx in range(page_count):
                page = doc.load_page(idx)
                text = (page.get_text("text") or "").strip()
                if len(text) >= 20:
                    pages.append(
                        PDFPageContent(
                            page_number=idx + 1,
                            text=text,
                            is_scanned=False,
                        )
                    )
                else:
                    # Render page at 200 DPI for OCR
                    pix = page.get_pixmap(dpi=200)
                    pages.append(
                        PDFPageContent(
                            page_number=idx + 1,
                            text=text,
                            is_scanned=True,
                            image_bytes=pix.tobytes("png"),
                        )
                    )
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            f"Failed to parse PDF document: {exc}",
            status_code=400,
            code="MALFORMED_PDF",
        ) from exc

    return pages
