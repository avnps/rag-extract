"""Tests for the extraction pipeline."""

from pathlib import Path

import pytest

from rag_extract.extractors.docx import DocxExtractor
from rag_extract.extractors.pdf import PdfExtractor
from rag_extract.extractors.pptx import PptxExtractor
from rag_extract.models import ExtractionOptions, ExtractionResult
from rag_extract.pipeline import _get_extractor, extract


def test_get_extractor_pdf():
    options = ExtractionOptions()
    ext = _get_extractor(Path("test.pdf"), options)
    assert isinstance(ext, PdfExtractor)


def test_get_extractor_docx():
    options = ExtractionOptions()
    ext = _get_extractor(Path("test.docx"), options)
    assert isinstance(ext, DocxExtractor)


def test_get_extractor_doc():
    options = ExtractionOptions()
    ext = _get_extractor(Path("test.doc"), options)
    assert isinstance(ext, DocxExtractor)


def test_get_extractor_pptx():
    options = ExtractionOptions()
    ext = _get_extractor(Path("test.pptx"), options)
    assert isinstance(ext, PptxExtractor)


def test_get_extractor_ppt():
    options = ExtractionOptions()
    ext = _get_extractor(Path("test.ppt"), options)
    assert isinstance(ext, PptxExtractor)


def test_unsupported_format():
    options = ExtractionOptions()
    with pytest.raises(ValueError, match="Unsupported file format"):
        _get_extractor(Path("test.csv"), options)


def test_file_not_found():
    with pytest.raises(FileNotFoundError):
        extract("/nonexistent/file.pdf")


def test_extraction_result_serialization():
    result = ExtractionResult(
        source="test.pdf",
        format="pdf",
        text="hello world",
    )
    d = result.to_dict()
    assert d["source"] == "test.pdf"
    assert d["text"] == "hello world"
    assert "metadata" in d

    j = result.to_json()
    assert "hello world" in j
