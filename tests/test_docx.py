"""Tests for the DOCX extractor."""

from pathlib import Path

import pytest

from rag_extract.extractors.docx import DocxExtractor
from rag_extract.models import ExtractionOptions


@pytest.fixture
def simple_docx(tmp_path: Path) -> Path:
    """Create a minimal DOCX for testing."""
    import docx

    doc_path = tmp_path / "test.docx"
    doc = docx.Document()
    doc.add_heading("Test Document", level=1)
    doc.add_paragraph("This is the first paragraph.")
    doc.add_paragraph("This is the second paragraph.")

    # Add a table
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Alpha"
    table.cell(1, 1).text = "100"

    doc.save(str(doc_path))
    return doc_path


def test_simple_docx_extraction(simple_docx: Path):
    extractor = DocxExtractor(ExtractionOptions(ocr=False, extract_images=False))
    result = extractor.extract(simple_docx)
    assert "first paragraph" in result.text
    assert "second paragraph" in result.text
    assert result.format == "docx"


def test_docx_table_extraction(simple_docx: Path):
    extractor = DocxExtractor(ExtractionOptions(ocr=False, extract_images=False))
    result = extractor.extract(simple_docx)
    assert "Name" in result.text
    assert "Alpha" in result.text
    assert "100" in result.text
