"""PPT / PPTX extractor."""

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


class PptxExtractor(BaseExtractor):
    SUPPORTED_EXTENSIONS = (".pptx", ".ppt")

    def extract(self, path: Path) -> ExtractionResult:
        warnings: list[str] = []

        # Convert legacy .ppt to .pptx
        if path.suffix.lower() == ".ppt":
            path, conv_warnings = self._convert_ppt(path)
            warnings.extend(conv_warnings)

        return self._extract_pptx(path, warnings)

    def _convert_ppt(self, path: Path) -> tuple[Path, list[str]]:
        """Convert .ppt to .pptx via LibreOffice headless."""
        warnings: list[str] = []
        tmp_dir = tempfile.mkdtemp(prefix="rag_extract_")
        try:
            result = subprocess.run(
                [
                    self.options.libreoffice_path,
                    "--headless",
                    "--convert-to",
                    "pptx",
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

            converted = Path(tmp_dir) / (path.stem + ".pptx")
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

    def _extract_pptx(self, path: Path, warnings: list[str]) -> ExtractionResult:
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        prs = Presentation(str(path))
        pages: list[PageContent] = []
        ocr_applied = False

        for slide_num, slide in enumerate(prs.slides, start=1):
            texts: list[str] = []
            images_ocr: list[str] = []

            for shape in slide.shapes:
                # Text frames
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = paragraph.text.strip()
                        if text:
                            texts.append(text)

                # Tables
                if shape.has_table:
                    table = shape.table
                    for row in table.rows:
                        row_text = " | ".join(
                            cell.text.strip() for cell in row.cells if cell.text.strip()
                        )
                        if row_text:
                            texts.append(row_text)

                # Images
                if (
                    self.options.extract_images
                    and shape.shape_type == MSO_SHAPE_TYPE.PICTURE
                ):
                    try:
                        img_blob = shape.image.blob
                        img = Image.open(io.BytesIO(img_blob))
                        if img.width < 50 or img.height < 50:
                            continue
                        img_text = _ocr_image(img, self.options.ocr_language)
                        if img_text:
                            images_ocr.append(img_text)
                            ocr_applied = True
                    except Exception as exc:  # noqa: BLE001
                        warnings.append(
                            f"Image extraction failed on slide {slide_num}: {exc}"
                        )

            # Slide notes
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes_text = slide.notes_slide.notes_text_frame.text.strip()
                if notes_text:
                    texts.append(f"[Speaker Notes] {notes_text}")

            slide_text = "\n".join(texts)
            if self.options.normalize:
                slide_text = normalize_text(slide_text)
                images_ocr = [normalize_text(t) for t in images_ocr]

            pages.append(PageContent(page=slide_num, text=slide_text, images_ocr=images_ocr))

        full_text = "\n\n".join(
            p.text + ("\n" + "\n".join(p.images_ocr) if p.images_ocr else "") for p in pages
        )

        metadata = DocumentMetadata(
            title=prs.core_properties.title or None,
            author=prs.core_properties.author or None,
            subject=prs.core_properties.subject or None,
            page_count=len(pages),
            created=prs.core_properties.created,
            modified=prs.core_properties.modified,
        )

        return ExtractionResult(
            source=str(path),
            format="pptx" if path.suffix.lower() == ".pptx" else "ppt",
            metadata=metadata,
            text=full_text,
            pages=pages,
            ocr_applied=ocr_applied,
            warnings=warnings,
        )
