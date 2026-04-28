"""Unified extraction pipeline — the main public API."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

from rag_extract.extractors.base import BaseExtractor
from rag_extract.extractors.docx import DocxExtractor
from rag_extract.extractors.pdf import PdfExtractor
from rag_extract.extractors.pptx import PptxExtractor
from rag_extract.models import ExtractionOptions, ExtractionResult

logger = logging.getLogger(__name__)

# Registry of available extractors (order matters for matching)
_EXTRACTOR_CLASSES: list[type[BaseExtractor]] = [
    PdfExtractor,
    DocxExtractor,
    PptxExtractor,
]


def _get_extractor(path: Path, options: ExtractionOptions) -> BaseExtractor:
    """Return the appropriate extractor for *path* based on its extension."""
    for cls in _EXTRACTOR_CLASSES:
        extractor = cls(options)
        if extractor.can_handle(path):
            return extractor
    supported = []
    for cls in _EXTRACTOR_CLASSES:
        supported.extend(cls.SUPPORTED_EXTENSIONS)
    raise ValueError(
        f"Unsupported file format: {path.suffix!r}. "
        f"Supported extensions: {', '.join(supported)}"
    )


def extract(
    source: str | Path,
    *,
    ocr: bool = True,
    normalize: bool = True,
    ocr_language: str = "eng",
    extract_images: bool = True,
    ocr_threshold: float = 0.1,
    libreoffice_path: str = "libreoffice",
) -> ExtractionResult:
    """Extract text and metadata from a document file.

    Parameters
    ----------
    source : str or Path
        Path to the document file.
    ocr : bool
        Enable OCR for scanned pages / embedded images.
    normalize : bool
        Apply text normalization (Unicode, whitespace, dehyphenation).
    ocr_language : str
        Tesseract language code (e.g. ``"eng"``, ``"deu"``).
    extract_images : bool
        OCR text from images embedded in the document.
    ocr_threshold : float
        For PDFs — minimum text-to-area ratio below which a page is
        considered scanned and OCR is triggered.
    libreoffice_path : str
        Path to the LibreOffice binary (for legacy .doc/.ppt conversion).

    Returns
    -------
    ExtractionResult
        Structured result with ``.text``, ``.pages``, ``.metadata``.
    """
    path = Path(source).resolve()
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    options = ExtractionOptions(
        ocr=ocr,
        ocr_language=ocr_language,
        normalize=normalize,
        extract_images=extract_images,
        ocr_threshold=ocr_threshold,
        libreoffice_path=libreoffice_path,
    )

    extractor = _get_extractor(path, options)
    logger.info("Extracting %s with %s", path.name, type(extractor).__name__)
    return extractor.extract(path)


def extract_batch(
    sources: Sequence[str | Path],
    *,
    ocr: bool = True,
    normalize: bool = True,
    ocr_language: str = "eng",
    extract_images: bool = True,
    ocr_threshold: float = 0.1,
    libreoffice_path: str = "libreoffice",
) -> list[ExtractionResult]:
    """Extract text from multiple documents.

    Returns a list of :class:`ExtractionResult` in the same order as *sources*.
    If a single file fails, its result is replaced with an ``ExtractionResult``
    containing the error in ``warnings`` and empty text.
    """
    results: list[ExtractionResult] = []
    for src in sources:
        try:
            result = extract(
                src,
                ocr=ocr,
                normalize=normalize,
                ocr_language=ocr_language,
                extract_images=extract_images,
                ocr_threshold=ocr_threshold,
                libreoffice_path=libreoffice_path,
            )
            results.append(result)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to extract %s: %s", src, exc)
            results.append(
                ExtractionResult(
                    source=str(src),
                    format=Path(src).suffix.lstrip("."),
                    text="",
                    warnings=[f"Extraction failed: {exc}"],
                )
            )
    return results
