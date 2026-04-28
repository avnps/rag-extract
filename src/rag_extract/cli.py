"""Command-line interface for rag-extract."""

from __future__ import annotations

import json
from pathlib import Path

import click

from rag_extract.pipeline import extract, extract_batch


@click.command("rag-extract")
@click.argument("files", nargs=-1, required=True, type=click.Path(exists=True))
@click.option("-o", "--output", type=click.Path(), default=None, help="Output file path")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["text", "json", "jsonl"]),
    default="text",
    help="Output format",
)
@click.option("--ocr/--no-ocr", default=True, help="Enable/disable OCR")
@click.option("--lang", default="eng", help="Tesseract language code")
@click.option("--no-normalize", is_flag=True, help="Disable text normalization")
@click.option("--no-images", is_flag=True, help="Skip OCR on embedded images")
@click.option(
    "--ocr-threshold",
    type=float,
    default=0.1,
    help="Text-to-area ratio threshold for OCR triggering on PDF pages",
)
@click.option("--libreoffice", default="libreoffice", help="Path to LibreOffice binary")
def main(
    files: tuple[str, ...],
    output: str | None,
    output_format: str,
    ocr: bool,
    lang: str,
    no_normalize: bool,
    no_images: bool,
    ocr_threshold: float,
    libreoffice: str,
) -> None:
    """Extract text from PDF, DOC, DOCX, PPT, PPTX documents."""
    kwargs = {
        "ocr": ocr,
        "normalize": not no_normalize,
        "ocr_language": lang,
        "extract_images": not no_images,
        "ocr_threshold": ocr_threshold,
        "libreoffice_path": libreoffice,
    }

    if len(files) == 1:
        result = extract(files[0], **kwargs)
        results = [result]
    else:
        results = extract_batch(files, **kwargs)

    out = _format_output(results, output_format)

    if output:
        Path(output).write_text(out, encoding="utf-8")
        click.echo(f"Written to {output}")
    else:
        click.echo(out)


def _format_output(results: list, output_format: str) -> str:
    if output_format == "text":
        parts = []
        for r in results:
            header = f"=== {r.source} ({r.format}) ==="
            parts.append(f"{header}\n{r.text}")
        return "\n\n".join(parts)

    if output_format == "json":
        data = [r.to_dict() for r in results]
        if len(data) == 1:
            data = data[0]
        return json.dumps(data, indent=2, default=str)

    if output_format == "jsonl":
        lines = [json.dumps(r.to_dict(), default=str) for r in results]
        return "\n".join(lines)

    return ""


if __name__ == "__main__":
    main()
