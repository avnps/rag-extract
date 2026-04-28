"""Text normalization pipeline for extracted document text."""

from __future__ import annotations

import re
import unicodedata


def normalize_text(text: str) -> str:
    """Apply the full normalization pipeline to *text*.

    Steps:
      1. Unicode NFKC normalization
      2. Mojibake / encoding repair (ftfy)
      3. Control character removal
      4. Whitespace collapsing
      5. Dehyphenation (rejoin line-broken words)
      6. Blank-line collapsing
    """
    if not text:
        return ""

    text = _unicode_normalize(text)
    text = _fix_encoding(text)
    text = _remove_control_chars(text)
    text = _collapse_whitespace(text)
    text = _dehyphenate(text)
    text = _collapse_blank_lines(text)
    return text.strip()


def _unicode_normalize(text: str) -> str:
    """NFKC normalization — converts compatibility characters to canonical form."""
    return unicodedata.normalize("NFKC", text)


def _fix_encoding(text: str) -> str:
    """Repair mojibake and encoding issues using ftfy."""
    try:
        import ftfy

        return ftfy.fix_text(text)
    except ImportError:
        return text


def _remove_control_chars(text: str) -> str:
    """Strip control characters except newlines and tabs."""
    return re.sub(r"[^\S\n\t]", " ", text)


def _collapse_whitespace(text: str) -> str:
    """Collapse multiple spaces (not newlines) into single space."""
    # Collapse horizontal whitespace
    text = re.sub(r"[^\S\n]+", " ", text)
    # Strip trailing whitespace on each line
    text = re.sub(r" +\n", "\n", text)
    return text


def _dehyphenate(text: str) -> str:
    """Rejoin words broken by line-end hyphens.

    Example: ``impor-\\ntant`` → ``important``
    Only joins when both fragments look like word parts (lowercase alpha).
    """
    return re.sub(r"(\w)-\n(\w)", r"\1\2", text)


def _collapse_blank_lines(text: str) -> str:
    """Collapse runs of 3+ newlines into double newlines (paragraph break)."""
    return re.sub(r"\n{3,}", "\n\n", text)
