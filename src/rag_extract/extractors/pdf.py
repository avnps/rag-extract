"""PDF extractor with pdfplumber + PyMuPDF, OCR fallback, and table extraction.

Uses pdfplumber for native text and lattice-table extraction, and PyMuPDF
(fitz) for OCR fallback on scanned pages, embedded-image OCR, and page
rendering.  The two libraries may disagree on page count (e.g. malformed
page trees, linearised PDFs) — we iterate over *max(pages)* so no page is
silently dropped.
"""

from __future__ import annotations

import csv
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
    TableData,
)
from rag_extract.normalizers.text import normalize_text

logger = logging.getLogger(__name__)

try:
    import pdfplumber

    _PDFPLUMBER_OK = True
except ImportError:
    _PDFPLUMBER_OK = False


# ── OCR helpers ──────────────────────────────────────────────────────────────


def _ocr_image(image: Image.Image, language: str) -> str:
    """Run Tesseract OCR on a PIL Image. Returns empty string on failure."""
    try:
        import pytesseract

        return pytesseract.image_to_string(image, lang=language).strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR failed: %s", exc)
        return ""


def _page_needs_ocr(text: str, threshold_chars: int = 30) -> bool:
    """A page needs OCR when its extracted text is very short."""
    return len(text.strip()) < threshold_chars


def _page_needs_ocr_ratio(page: fitz.Page, threshold: float) -> bool:
    """Heuristic: a page needs OCR when its text-to-area ratio is below *threshold*."""
    text = page.get_text("text")
    char_count = len(text.strip())
    area = page.rect.width * page.rect.height
    if area == 0:
        return True
    return char_count / area < threshold


# ── Table helpers ────────────────────────────────────────────────────────────


def _clean_raw_rows(raw: list) -> list[list[str]]:
    cleaned: list[list[str]] = []
    for row in raw:
        if row is None:
            continue
        cells = [str(c or "").strip() for c in row]
        if any(c for c in cells):
            cleaned.append(cells)
    return cleaned


def _rows_to_markdown(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    padded = [(r + [""] * width)[:width] for r in rows]

    def fmt(r: list[str]) -> str:
        return "| " + " | ".join(c.replace("|", "\\|").replace("\n", " ") for c in r) + " |"

    lines = [fmt(padded[0]), fmt(["---"] * width)]
    lines += [fmt(r) for r in padded[1:]]
    return "\n".join(lines)


def _rows_to_csv(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().strip()


def _rows_to_html(rows: list[list[str]]) -> str:
    if not rows:
        return ""

    def esc(t: str) -> str:
        return (
            t.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;")
        )

    lines = ['<table border="1" cellpadding="4" cellspacing="0">', "  <thead><tr>"]
    lines += [f"    <th>{esc(c)}</th>" for c in rows[0]]
    lines += ["  </tr></thead>", "  <tbody>"]
    for row in rows[1:]:
        lines.append("  <tr>")
        lines += [f"    <td>{esc(c)}</td>" for c in row]
        lines.append("  </tr>")
    lines += ["  </tbody>", "</table>"]
    return "\n".join(lines)


def _extract_tables_from_plumber_page(plumb_page, page_num: int) -> list[TableData]:
    """Extract tables from a pdfplumber page object."""
    try:
        settings = {
            "snap_tolerance": 3,
            "join_tolerance": 3,
            "edge_min_length": 3,
            "intersection_tolerance": 3,
        }
        raw_tables = plumb_page.extract_tables(table_settings=settings) or []
    except Exception as exc:  # noqa: BLE001
        logger.debug("pdfplumber table error on page %d: %s", page_num, exc)
        return []

    result: list[TableData] = []
    for idx, raw in enumerate(raw_tables):
        rows = _clean_raw_rows(raw)
        if len(rows) < 2:
            continue
        n_cols = max((len(r) for r in rows), default=0)
        if n_cols < 2:
            continue
        result.append(
            TableData(
                table_index=idx,
                rows=rows,
                markdown=_rows_to_markdown(rows),
                csv_string=_rows_to_csv(rows),
                html=_rows_to_html(rows),
                n_rows=len(rows),
                n_cols=n_cols,
                method="pdfplumber",
            )
        )
    return result


# ── Main extractor ───────────────────────────────────────────────────────────


class PdfExtractor(BaseExtractor):
    SUPPORTED_EXTENSIONS = (".pdf",)

    def extract(self, path: Path) -> ExtractionResult:
        mupdf_doc = fitz.open(str(path))
        plumber_doc = None
        if _PDFPLUMBER_OK:
            try:
                plumber_doc = pdfplumber.open(str(path))
            except Exception as exc:  # noqa: BLE001
                logger.warning("pdfplumber could not open %s: %s", path.name, exc)

        plumb_pages = plumber_doc.pages if plumber_doc else []
        mupdf_count = len(mupdf_doc)
        plumb_count = len(plumb_pages)
        total_pages = max(plumb_count, mupdf_count)

        if plumb_pages and plumb_count != mupdf_count:
            logger.warning(
                "Page-count mismatch for %s: pdfplumber=%d, PyMuPDF=%d. "
                "Iterating over all %d pages so nothing is silently dropped.",
                path.name,
                plumb_count,
                mupdf_count,
                total_pages,
            )

        pages: list[PageContent] = []
        ocr_applied = False
        warnings: list[str] = []

        for i in range(total_pages):
            page_num = i + 1
            pp = plumb_pages[i] if i < plumb_count else None
            mp = mupdf_doc[i] if i < mupdf_count else None

            # ── text extraction ──────────────────────────────────────────
            native_text = ""
            if pp is not None:
                native_text = (pp.extract_text() or "").strip()

            if not native_text and mp is not None:
                native_text = mp.get_text("text").strip()

            text = native_text
            needs_ocr = False

            if self.options.ocr and mp is not None:
                needs_fallback = (
                    _page_needs_ocr(native_text)
                    or _page_needs_ocr_ratio(mp, self.options.ocr_threshold)
                )
                if needs_fallback:
                    pix = mp.get_pixmap(dpi=300)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = _ocr_image(img, self.options.ocr_language)
                    if ocr_text:
                        text = ocr_text
                        ocr_applied = True
                        needs_ocr = True

            # ── embedded image OCR ───────────────────────────────────────
            images_ocr: list[str] = []
            if self.options.extract_images and mp is not None:
                for img_info in mp.get_images(full=True):
                    try:
                        xref = img_info[0]
                        base_image = mupdf_doc.extract_image(xref)
                        img_bytes = base_image["image"]
                        img = Image.open(io.BytesIO(img_bytes))
                        if img.width < 50 or img.height < 50:
                            continue
                        img_text = _ocr_image(img, self.options.ocr_language)
                        if img_text:
                            images_ocr.append(img_text)
                            ocr_applied = True
                    except Exception as exc:  # noqa: BLE001
                        warnings.append(f"Image extraction failed on page {page_num}: {exc}")

            # ── table extraction ─────────────────────────────────────────
            tables: list[TableData] = []
            if pp is not None and not needs_ocr:
                tables = _extract_tables_from_plumber_page(pp, page_num)

            # ── normalise ────────────────────────────────────────────────
            if self.options.normalize:
                text = normalize_text(text)
                images_ocr = [normalize_text(t) for t in images_ocr]

            pages.append(
                PageContent(
                    page=page_num,
                    text=text,
                    images_ocr=images_ocr,
                    tables=tables,
                )
            )

        # ── assemble full text ───────────────────────────────────────────
        full_text = "\n\n".join(
            p.text + ("\n" + "\n".join(p.images_ocr) if p.images_ocr else "") for p in pages
        )

        metadata = _extract_metadata(mupdf_doc)
        mupdf_doc.close()
        if plumber_doc:
            plumber_doc.close()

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

        clean = date_str.replace("D:", "").split("+")[0].split("-")[0].split("Z")[0]
        clean = clean.ljust(14, "0")
        return datetime.strptime(clean[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except (ValueError, IndexError):
        return None
