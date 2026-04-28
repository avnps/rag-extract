"""PDF extractor with OCR fallback for scanned pages."""

from __future__ import annotations

import io
import logging
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image

from rag_extract.extractors.base import BaseExtractor
from rag_extract.models import (
    DocumentMetadata,
    ExtractionResult,
    PageContent,
)
from rag_extract.normalizers.text import normalize_text

logger = logging.getLogger(__name__)


def _ocr_image(image: Image.Image, language: str) -> str:
    """Run Tesseract OCR on a PIL Image. Returns empty string on failure."""
    try:
        import pytesseract

        return pytesseract.image_to_string(image, lang=language).strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR failed: %s", exc)
        return ""


def _page_needs_ocr(page: fitz.Page, threshold: float) -> bool:
    """Heuristic: a page needs OCR when its text-to-area ratio is below *threshold*."""
    text = page.get_text("text")
    char_count = len(text.strip())
    area = page.rect.width * page.rect.height
    if area == 0:
        return True
    ratio = char_count / area
    return ratio < threshold


class PdfExtractor(BaseExtractor):
    SUPPORTED_EXTENSIONS = (".pdf",)

    def extract(self, path: Path) -> ExtractionResult:
        doc = fitz.open(str(path))
        pages: list[PageContent] = []
        ocr_applied = False
        warnings: list[str] = []

        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text")
            images_ocr: list[str] = []

            # OCR fallback for scanned pages
            if self.options.ocr and _page_needs_ocr(page, self.options.ocr_threshold):
                pix = page.get_pixmap(dpi=300)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_text = _ocr_image(img, self.options.ocr_language)
                if ocr_text:
                    text = ocr_text
                    ocr_applied = True

            # OCR embedded images
            if self.options.extract_images:
                for img_info in page.get_images(full=True):
                    try:
                        xref = img_info[0]
                        base_image = doc.extract_image(xref)
                        img_bytes = base_image["image"]
                        img = Image.open(io.BytesIO(img_bytes))
                        # Skip tiny images (icons, bullets)
                        if img.width < 50 or img.height < 50:
                            continue
                        img_text = _ocr_image(img, self.options.ocr_language)
                        if img_text:
                            images_ocr.append(img_text)
                            ocr_applied = True
                    except Exception as exc:  # noqa: BLE001
                        warnings.append(f"Image extraction failed on page {page_num + 1}: {exc}")

            if self.options.normalize:
                text = normalize_text(text)
                images_ocr = [normalize_text(t) for t in images_ocr]

            pages.append(PageContent(page=page_num + 1, text=text, images_ocr=images_ocr))

        full_text = "\n\n".join(
            p.text + ("\n" + "\n".join(p.images_ocr) if p.images_ocr else "") for p in pages
        )

        metadata = _extract_metadata(doc)
        doc.close()

        return ExtractionResult(
            source=str(path),
            format="pdf",
            metadata=metadata,
            text=full_text,
            pages=pages,
            ocr_applied=ocr_applied,
            warnings=warnings,
        )


def _extract_metadata(doc: fitz.Document) -> DocumentMetadata:
    meta = doc.metadata or {}
    page_count = len(doc)

    created = _parse_pdf_date(meta.get("creationDate"))
    modified = _parse_pdf_date(meta.get("modDate"))

    return DocumentMetadata(
        title=meta.get("title") or None,
        author=meta.get("author") or None,
        subject=meta.get("subject") or None,
        creator=meta.get("creator") or None,
        page_count=page_count,
        created=created,
        modified=modified,
    )


def _parse_pdf_date(date_str: str | None) -> None:
    """Parse PDF date format D:YYYYMMDDHHmmSS. Returns None on failure."""
    if not date_str:
        return None
    try:
        from datetime import datetime, timezone

        # Strip D: prefix and timezone suffix
        clean = date_str.replace("D:", "").split("+")[0].split("-")[0].split("Z")[0]
        # Pad if short
        clean = clean.ljust(14, "0")
        return datetime.strptime(clean[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except (ValueError, IndexError):
        return None
