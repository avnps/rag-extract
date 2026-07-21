"""Data models for extraction results."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TableData(BaseModel):
    """A single table extracted from a page."""

    table_index: int = Field(description="0-based index of the table on its page")
    rows: list[list[str]] = Field(default_factory=list, description="Raw cell values")
    markdown: str = Field(default="", description="Markdown representation")
    csv_string: str = Field(default="", description="CSV representation")
    html: str = Field(default="", description="HTML <table> representation")
    n_rows: int = 0
    n_cols: int = 0
    method: str = Field(default="pdfplumber", description="Extraction method used")


class PageContent(BaseModel):
    """Content of a single page or slide."""

    page: int = Field(description="1-based page/slide number")
    text: str = Field(description="Normalized text content of the page")
    images_ocr: list[str] = Field(
        default_factory=list,
        description="OCR text extracted from images on this page",
    )
    tables: list[TableData] = Field(
        default_factory=list,
        description="Tables extracted from this page",
    )


class DocumentMetadata(BaseModel):
    """Metadata extracted from the document."""

    title: str | None = None
    author: str | None = None
    subject: str | None = None
    creator: str | None = None
    page_count: int = 0
    created: datetime | None = None
    modified: datetime | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class ExtractionResult(BaseModel):
    """Complete extraction result for a single document."""

    source: str = Field(description="Original file path")
    format: str = Field(description="Detected format: pdf, docx, pptx, doc, ppt")
    metadata: DocumentMetadata = Field(default_factory=DocumentMetadata)
    text: str = Field(description="Full normalized text")
    pages: list[PageContent] = Field(default_factory=list)
    ocr_applied: bool = Field(default=False, description="Whether OCR was used")
    warnings: list[str] = Field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")

    def to_json(self, indent: int = 2) -> str:
        return self.model_dump_json(indent=indent)


class ExtractionOptions(BaseModel):
    """Options controlling extraction behavior."""

    ocr: bool = Field(default=True, description="Enable OCR for scanned pages / embedded images")
    ocr_language: str = Field(default="eng", description="Tesseract language code")
    normalize: bool = Field(default=True, description="Apply text normalization")
    extract_images: bool = Field(
        default=True, description="OCR images embedded in documents"
    )
    ocr_threshold: float = Field(
        default=0.1,
        description="Minimum text-to-area ratio below which OCR is triggered for a PDF page",
    )
    libreoffice_path: str = Field(
        default="libreoffice",
        description="Path to LibreOffice binary for legacy format conversion",
    )
