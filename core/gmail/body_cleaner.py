"""
Email body cleaning pipeline:
    1. HTML -> plain text (BeautifulSoup)
    2. Remove email signatures (common delimiters)
    3. Remove quoted replies (leading > or -----Original Message-----)
    4. Collapse excessive whitespace
    5. Truncate to max_length
"""

from __future__ import annotations

import re


def clean_email_body(raw_html_or_text: str, max_length: int = 8000) -> str:
    """Clean an email body for AI processing."""
    text = _html_to_text(raw_html_or_text)
    text = _remove_quotes(text)
    text = _remove_signature(text)
    text = _collapse_whitespace(text)
    return text[:max_length].strip()


def _html_to_text(raw: str) -> str:
    if "<" not in raw or ">" not in raw:
        return raw
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(raw, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        return soup.get_text(separator="\n")
    except ImportError:
        text = re.sub(r"<[^>]+>", " ", raw)
        # Use html.unescape instead of regex for entities
        import html
        text = html.unescape(text)
        return text


_SIGNATURE_PATTERNS = [
    r"(?m)^\s*--\s*$.*",
    r"(?m)^\s*—\s*$.*",
    r"(?m)^\s*__\s*$.*",
    r"(?m)^Sent from my.*",
    r"(?m)^Best regards[,\s]*.*",
    r"(?m)^Regards[,\s]*.*",
    r"(?m)^Thanks[,\s]*.*",
    r"(?m)^Cheers[,\s]*.*",
    r"(?m)^Sincerely[,\s]*.*",
    r"(?m)^Yours sincerely[,\s]*.*",
    r"(?m)^此致敬礼.*",
    r"(?m)^顺祝商祺.*",
    r"(?m)^祝好.*",
]


def _remove_signature(text: str) -> str:
    for pattern in _SIGNATURE_PATTERNS:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.DOTALL)
    return text


_QUOTE_PATTERNS = [
    r"(?m)^>+.*$",
    r"(?m)^\|.*$",
    r"-----Original Message-----.*",
    r"On .* wrote:.*",
    r"From: .*\nSent: .*\nTo: .*\nSubject: .*",
    r"_{10,}",
    r"-{10,}",
]


def _remove_quotes(text: str) -> str:
    for pattern in _QUOTE_PATTERNS:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.DOTALL)
    return text


def _collapse_whitespace(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
