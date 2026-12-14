"""Lightweight deterministic PII redaction prior to external LLM calls.

Masks payment card numbers, government ID / SSN patterns, API secrets/tokens,
phone numbers, and (optionally) email addresses before text leaves the host.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict

_SECRET_PAT = re.compile(
    r"(?:Bearer\s+[A-Za-z0-9._\-]{16,}|sk-(?:ant-|proj-)?[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{20,})"
)
_CARD_PAT = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_CN_ID_PAT = re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")
_US_SSN_PAT = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_PHONE_PAT = re.compile(
    r"(?:(?<!\d)\+\d{1,3}[\s\-]?\d{4}[\s\-]?\d{4,6}(?!\d)|(?<!\d)1[3-9]\d{9}(?!\d)|(?<!\d)\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}(?!\d))"
)
_EMAIL_PAT = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")


@dataclass
class RedactionResult:
    """Output of a PII redaction pass."""

    text: str
    counts: Dict[str, int] = field(default_factory=dict)

    @property
    def redacted_any(self) -> bool:
        return sum(self.counts.values()) > 0


def _luhn_or_card_like(raw: str) -> bool:
    digits = [int(ch) for ch in raw if ch.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    checksum = 0
    parity = len(digits) % 2
    for idx, d in enumerate(digits):
        if idx % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        checksum += d
    return checksum % 10 == 0 or len(digits) == 16


def redact_pii(text: str, *, redact_emails: bool = True) -> RedactionResult:
    """Mask sensitive PII tokens in ``text`` and return redacted string + counts."""
    if not text:
        return RedactionResult(text=text, counts={})

    counts: Dict[str, int] = {}
    out = text

    def _sub(pat: re.Pattern[str], label: str, placeholder: str, validator=None) -> None:
        nonlocal out
        hit = 0

        def _repl(match: re.Match[str]) -> str:
            nonlocal hit
            val = match.group(0)
            if validator is not None and not validator(val):
                return val
            hit += 1
            return placeholder

        out = pat.sub(_repl, out)
        if hit:
            counts[label] = counts.get(label, 0) + hit

    _sub(_SECRET_PAT, "secret", "[REDACTED_SECRET]")
    _sub(_CN_ID_PAT, "national_id", "[REDACTED_ID]")
    _sub(_US_SSN_PAT, "national_id", "[REDACTED_ID]")
    _sub(_CARD_PAT, "card", "[REDACTED_CARD]", validator=_luhn_or_card_like)
    _sub(_PHONE_PAT, "phone", "[REDACTED_PHONE]")
    if redact_emails:
        _sub(_EMAIL_PAT, "email", "[REDACTED_EMAIL]")

    return RedactionResult(text=out, counts=counts)
