"""Tests for the PPTX extractor."""

from pathlib import Path

import pytest

from rag_extract.extractors.pptx import PptxExtractor
from rag_extract.models import ExtractionOptions


@pytest.fixture
def simple_pptx(tmp_path: Path) -> Path:
    """Create a minimal PPTX for testing."""
    from pptx import Presentation

    prs = Presentation()
    slide_layout = prs.slide_layouts[1]  # Title and Content

    # Slide 1
    slide1 = prs.slides.add_slide(slide_layout)
    slide1.shapes.title.text = "Welcome Slide"
    slide1.placeholders[1].text = "Introduction to RAG pipeline"

    # Slide 2
    slide2 = prs.slides.add_slide(slide_layout)
    slide2.shapes.title.text = "Details"
    slide2.placeholders[1].text = "Some detailed content here"

    pptx_path = tmp_path / "test.pptx"
    prs.save(str(pptx_path))
    return pptx_path


def test_simple_pptx_extraction(simple_pptx: Path):
    extractor = PptxExtractor(ExtractionOptions(ocr=False, extract_images=False))
    result = extractor.extract(simple_pptx)
    assert "Welcome Slide" in result.text
    assert "Introduction to RAG pipeline" in result.text
    assert result.format == "pptx"
    assert len(result.pages) == 2


def test_pptx_multi_slide(simple_pptx: Path):
    extractor = PptxExtractor(ExtractionOptions(ocr=False, extract_images=False))
    result = extractor.extract(simple_pptx)
    assert result.pages[0].page == 1
    assert result.pages[1].page == 2
    assert "Details" in result.pages[1].text
    assert result.metadata.page_count == 2
