"""Tests for the PDF extractor (requires sample files)."""

from pathlib import Path

import fitz
import pytest

from rag_extract.extractors.pdf import PdfExtractor
from rag_extract.models import ExtractionOptions


@pytest.fixture
def simple_pdf(tmp_path: Path) -> Path:
    """Create a minimal PDF with text for testing."""
    pdf_path = tmp_path / "test.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hello World\nThis is a test document.", fontsize=12)
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


@pytest.fixture
def multi_page_pdf(tmp_path: Path) -> Path:
    """Create a multi-page PDF."""
    pdf_path = tmp_path / "multi.pdf"
    doc = fitz.open()
    for i in range(3):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1} content here.", fontsize=12)
    doc.save(str(pdf_path))
    doc.close()
    return pdf_path


def test_simple_pdf_extraction(simple_pdf: Path):
    extractor = PdfExtractor(ExtractionOptions(ocr=False))
    result = extractor.extract(simple_pdf)
    assert "Hello World" in result.text
    assert "test document" in result.text
    assert result.format == "pdf"
    assert len(result.pages) == 1
    assert result.metadata.page_count == 1


def test_multi_page_pdf(multi_page_pdf: Path):
    extractor = PdfExtractor(ExtractionOptions(ocr=False))
    result = extractor.extract(multi_page_pdf)
    assert len(result.pages) == 3
    assert result.metadata.page_count == 3
    for i, page in enumerate(result.pages):
        assert page.page == i + 1
        assert f"Page {i + 1}" in page.text


def test_pdf_normalization(simple_pdf: Path):
    extractor = PdfExtractor(ExtractionOptions(ocr=False, normalize=True))
    result = extractor.extract(simple_pdf)
    # Should have clean text without excessive whitespace
    assert "\n\n\n" not in result.text
