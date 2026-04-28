"""Abstract base extractor."""

from __future__ import annotations

import abc
from pathlib import Path

from rag_extract.models import ExtractionOptions, ExtractionResult


class BaseExtractor(abc.ABC):
    """Base class all format extractors must implement."""

    SUPPORTED_EXTENSIONS: tuple[str, ...] = ()

    def __init__(self, options: ExtractionOptions | None = None) -> None:
        self.options = options or ExtractionOptions()

    @abc.abstractmethod
    def extract(self, path: Path) -> ExtractionResult:
        """Extract text and metadata from *path* and return an ExtractionResult."""

    def can_handle(self, path: Path) -> bool:
        return path.suffix.lower() in self.SUPPORTED_EXTENSIONS
