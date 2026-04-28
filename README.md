# rag-extract

Generalized document extraction pipeline for RAG (Retrieval-Augmented Generation) projects. Extracts clean, normalized text from **PDF, DOC/DOCX, PPT/PPTX** with OCR support for scanned documents and embedded images.

## Features

- **Multi-format support**: PDF, DOC, DOCX, PPT, PPTX
- **OCR fallback**: Automatically detects scanned PDF pages and runs Tesseract OCR
- **Image OCR**: Extracts text from embedded images in all formats
- **Text normalization**: Unicode NFKC, mojibake repair (ftfy), whitespace cleanup, dehyphenation
- **Structured output**: Per-page/slide text, metadata, and JSON serialization
- **CLI & Python API**: Use from code or the command line
- **Legacy format support**: Converts `.doc` and `.ppt` via LibreOffice headless

## Installation

```bash
pip install -e .
```

### System Dependencies

- **Tesseract OCR** (for OCR features):
  ```bash
  sudo apt-get install tesseract-ocr
  ```
- **LibreOffice** (for legacy `.doc`/`.ppt` conversion):
  ```bash
  sudo apt-get install libreoffice
  ```

## Quick Start

### Python API

```python
from rag_extract import extract

# Single file
result = extract("report.pdf")
print(result.text)              # Full normalized text
print(result.pages)             # Per-page text
print(result.metadata)          # Title, author, page count, etc.
print(result.ocr_applied)       # Whether OCR was needed

# Batch processing
from rag_extract import extract_batch
results = extract_batch(["a.pdf", "b.docx", "c.pptx"])

# With options
result = extract("scan.pdf", ocr=True, ocr_language="eng", normalize=True)
```

### CLI

```bash
# Plain text to stdout
rag-extract report.pdf

# JSON output
rag-extract report.pdf --format json -o result.json

# Batch JSONL
rag-extract *.pptx --format jsonl -o results.jsonl

# OCR a scanned PDF
rag-extract scanned.pdf --ocr --lang eng

# Disable normalization
rag-extract report.pdf --no-normalize
```

## Output Schema

```json
{
  "source": "report.pdf",
  "format": "pdf",
  "metadata": {
    "title": "Annual Report",
    "author": "John Doe",
    "page_count": 12,
    "created": "2024-01-15T00:00:00Z"
  },
  "text": "Full normalized text...",
  "pages": [
    {"page": 1, "text": "Page 1 content...", "images_ocr": []},
    {"page": 2, "text": "Page 2 content...", "images_ocr": ["Text from chart image"]}
  ],
  "ocr_applied": true,
  "warnings": []
}
```

## Normalization Pipeline

1. **Unicode NFKC** — canonical decomposition and compatibility composition
2. **Encoding repair** — fixes mojibake via [ftfy](https://github.com/rspeer/python-ftfy)
3. **Control character removal** — strips non-printable characters
4. **Whitespace collapsing** — normalizes runs of spaces, tabs
5. **Dehyphenation** — rejoins line-broken words (`impor-\ntant` → `important`)
6. **Blank line collapsing** — limits paragraph breaks to double newlines

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check src/ tests/
```

## Integration with RAG Pipelines

`rag-extract` gives you clean, structured text ready for chunking and embedding:

```python
from rag_extract import extract

# Extract
result = extract("knowledge_base.pdf")

# Chunk (use your preferred chunking strategy)
chunks = your_chunker(result.text)
# or chunk per-page:
chunks = [chunk for page in result.pages for chunk in your_chunker(page.text)]

# Embed and store
embeddings = your_embedding_model.encode(chunks)
your_vector_store.add(chunks, embeddings)
```

## License

MIT
