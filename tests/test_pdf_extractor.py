"""Tests for PDF text extraction."""
import os
import sys
from pathlib import Path

# Add project root to path for core.* imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from core.extraction.pdf_extractor import (
    MAX_TOTAL_CHARS,
    build_attachment_summary,
    extract_text_from_pdf_bytes,
)

FIXTURE_PDF = str(Path(__file__).resolve().parent / "fixtures" / "test_complaint.pdf")


def test_extract_real_pdf():
    """Normal PDF yields text."""
    if not os.path.exists(FIXTURE_PDF):
        pytest.skip("测试 PDF 不存在，请先运行 scripts/create_test_pdf.py")
    with open(FIXTURE_PDF, "rb") as f:
        result = extract_text_from_pdf_bytes(f.read(), "test_complaint.pdf")
    assert isinstance(result, str)
    assert len(result) > 0
    assert "ACC-20240315" in result


def test_extract_empty_bytes():
    """Empty bytes return empty string."""
    result = extract_text_from_pdf_bytes(b"", "empty.pdf")
    assert result == ""


def test_extract_invalid_bytes():
    """Invalid bytes return empty string without crashing."""
    result = extract_text_from_pdf_bytes(b"this is not a pdf", "bad.pdf")
    assert result == ""


def test_extract_truncation():
    """Long text is truncated."""
    import unittest.mock as mock

    long_text = "A" * 5000
    mock_page = mock.MagicMock()
    mock_page.extract_text.return_value = long_text
    mock_pdf = mock.MagicMock()
    mock_pdf.pages = [mock_page]
    mock_pdf.__enter__ = mock.MagicMock(return_value=mock_pdf)
    mock_pdf.__exit__ = mock.MagicMock(return_value=False)

    with mock.patch("pdfplumber.open", return_value=mock_pdf):
        result = extract_text_from_pdf_bytes(b"fake", "long.pdf")

    assert len(result) <= 2200
    assert "截断" in result


def test_build_summary_no_attachments():
    """No attachments returns placeholder."""
    result = build_attachment_summary([])
    assert result == "（无附件）"


def test_build_summary_with_content():
    """Attachments with content are merged."""
    attachments = [
        {"filename": "report.pdf", "extracted_text": "账户ID：ACC-001\n问题：无法登录"},
        {"filename": "screenshot.png", "extracted_text": ""},
    ]
    result = build_attachment_summary(attachments)
    assert "report.pdf" in result
    assert "ACC-001" in result
    assert "screenshot.png" in result
    assert "无法提取文字" in result


def test_build_summary_total_limit():
    """Total length limit truncates."""
    attachments = [
        {"filename": f"file{i}.pdf", "extracted_text": "X" * 2000}
        for i in range(5)
    ]
    result = build_attachment_summary(attachments)
    assert len(result) <= MAX_TOTAL_CHARS + 500
