"""DOC / DOCX extractor."""

from __future__ import annotations

import io
import logging
import subprocess
import tempfile
from pathlib import Path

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
    try:
        import pytesseract

        return pytesseract.image_to_string(image, lang=language).strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR failed on embedded image: %s", exc)
        return ""


class DocxExtractor(BaseExtractor):
    SUPPORTED_EXTENSIONS = (".docx", ".doc")

    def extract(self, path: Path) -> ExtractionResult:
        warnings: list[str] = []

        # Convert legacy .doc to .docx using LibreOffice
        if path.suffix.lower() == ".doc":
            path, conv_warnings = self._convert_doc(path)
            warnings.extend(conv_warnings)

        return self._extract_docx(path, warnings)

    def _convert_doc(self, path: Path) -> tuple[Path, list[str]]:
        """Convert .doc to .docx via LibreOffice headless."""
        warnings: list[str] = []
        tmp_dir = tempfile.mkdtemp(prefix="rag_extract_")
        try:
            result = subprocess.run(
                [
                    self.options.libreoffice_path,
                    "--headless",
                    "--convert-to",
                    "docx",
                    "--outdir",
                    tmp_dir,
                    str(path),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.returncode != 0:
                warnings.append(f"LibreOffice conversion warning: {result.stderr.strip()}")

            converted = Path(tmp_dir) / (path.stem + ".docx")
            if not converted.exists():
                raise FileNotFoundError(
                    f"LibreOffice conversion failed for {path}. "
                    f"stderr: {result.stderr.strip()}"
                )
            return converted, warnings
        except FileNotFoundError:
            raise
        except Exception as exc:
            raise RuntimeError(
                f"Failed to convert {path} — is LibreOffice installed? Error: {exc}"
            ) from exc

    def _extract_docx(self, path: Path, warnings: list[str]) -> ExtractionResult:
        import docx

        doc = docx.Document(str(path))
        ocr_applied = False

        # Extract paragraphs
        paragraphs: list[str] = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if text:
                paragraphs.append(text)

        # Extract tables
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paragraphs.append(row_text)

        # OCR embedded images
        images_ocr: list[str] = []
        if self.options.extract_images:
            for rel in doc.part.rels.values():
                if "image" in rel.reltype:
                    try:
                        img_blob = rel.target_part.blob
                        img = Image.open(io.BytesIO(img_blob))
                        if img.width < 50 or img.height < 50:
                            continue
                        img_text = _ocr_image(img, self.options.ocr_language)
                        if img_text:
                            images_ocr.append(img_text)
                            ocr_applied = True
                    except Exception as exc:  # noqa: BLE001
                        warnings.append(f"Image extraction failed: {exc}")

        full_text = "\n\n".join(paragraphs)
        if images_ocr:
            full_text += "\n\n" + "\n".join(images_ocr)

        if self.options.normalize:
            full_text = normalize_text(full_text)
            images_ocr = [normalize_text(t) for t in images_ocr]

        # Metadata
        core = doc.core_properties
        metadata = DocumentMetadata(
            title=core.title or None,
            author=core.author or None,
            subject=core.subject or None,
            page_count=len(paragraphs),  # approximate
            created=core.created,
            modified=core.modified,
        )

        # DOCX doesn't have real pages; treat whole doc as one page
        page = PageContent(page=1, text=full_text, images_ocr=images_ocr)

        return ExtractionResult(
            source=str(path),
            format="docx" if path.suffix.lower() == ".docx" else "doc",
            metadata=metadata,
            text=full_text,
            pages=[page],
            ocr_applied=ocr_applied,
            warnings=warnings,
        )
