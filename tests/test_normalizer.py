"""Tests for the text normalization pipeline."""

from rag_extract.normalizers.text import normalize_text


def test_empty_string():
    assert normalize_text("") == ""


def test_unicode_normalization():
    # NFKC: ﬁ ligature → fi
    assert "fi" in normalize_text("ﬁnance")


def test_whitespace_collapse():
    result = normalize_text("hello    world")
    assert result == "hello world"


def test_multiple_newlines_collapsed():
    result = normalize_text("para1\n\n\n\n\npara2")
    assert result == "para1\n\npara2"


def test_dehyphenation():
    result = normalize_text("impor-\ntant")
    assert result == "important"


def test_strip_leading_trailing():
    result = normalize_text("   hello   ")
    assert result == "hello"


def test_control_chars_removed():
    text = "hello\x00world"
    result = normalize_text(text)
    assert "\x00" not in result


def test_combined_normalization():
    text = "  The  ﬁrst   para-\ngraph.\n\n\n\nSecond   paragraph.  "
    result = normalize_text(text)
    assert "first" in result
    assert "paragraph." in result
    assert "\n\n\n" not in result
