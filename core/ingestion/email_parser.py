"""Parse Python email.message.Message into structured dict."""

import re
from email.header import decode_header
from email.message import Message
from email.utils import parseaddr
from typing import Any, Dict, List


def _decode_header_value(header_value: str) -> str:
    """Decode MIME-encoded header (RFC 2047) supporting UTF-8 / GBK / Base64."""
    if not header_value:
        return ""
    parts: List[str] = []
    try:
        decoded_fragments = decode_header(header_value)
    except Exception:
        return header_value

    for fragment, charset in decoded_fragments:
        if isinstance(fragment, bytes):
            try:
                parts.append(fragment.decode(charset or "utf-8", errors="replace"))
            except (LookupError, TypeError):
                # Unknown charset → try utf-8, fallback to latin-1
                try:
                    parts.append(fragment.decode("utf-8", errors="replace"))
                except UnicodeDecodeError:
                    parts.append(fragment.decode("latin-1", errors="replace"))
        else:
            parts.append(fragment)
    return "".join(parts)


def _get_text_body(msg: Message) -> str:
    """Extract the best available text representation of the body."""
    text_plain_parts: List[str] = []
    text_html_parts: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            disposition = str(part.get("Content-Disposition", "")).lower()
            if "attachment" in disposition:
                continue
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                text = payload.decode(charset, errors="replace")
            except (LookupError, UnicodeDecodeError):
                try:
                    text = payload.decode("utf-8", errors="replace")
                except UnicodeDecodeError:
                    text = payload.decode("latin-1", errors="replace")

            if content_type == "text/plain":
                text_plain_parts.append(text)
            elif content_type == "text/html":
                text_html_parts.append(text)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            try:
                text = payload.decode(charset, errors="replace")
            except (LookupError, UnicodeDecodeError):
                try:
                    text = payload.decode("utf-8", errors="replace")
                except UnicodeDecodeError:
                    text = payload.decode("latin-1", errors="replace")

            if msg.get_content_type() == "text/html":
                text_html_parts.append(text)
            else:
                text_plain_parts.append(text)

    if text_plain_parts:
        return "\n".join(text_plain_parts)

    if text_html_parts:
        html = "\n".join(text_html_parts)
        return re.sub(r"<[^>]+>", "", html)

    return ""


def _get_attachments(msg: Message) -> List[Dict[str, Any]]:
    """Extract attachments (skip inline parts and parts without filename)."""
    attachments: List[Dict[str, Any]] = []
    if not msg.is_multipart():
        return attachments

    for part in msg.walk():
        content_disposition = str(part.get("Content-Disposition", "")).lower()
        if "inline" in content_disposition and "attachment" not in content_disposition:
            continue

        filename = part.get_filename()
        if not filename:
            continue

        payload = part.get_payload(decode=True)
        if payload is None:
            continue

        # Skip oversized attachments (> 10 MB)
        if len(payload) > 10 * 1024 * 1024:
            print(f"[WARN] Skipping oversized attachment {filename} ({len(payload)} bytes)")
            continue

        attachments.append({
            "filename": filename,
            "content_type": part.get_content_type(),
            "data": payload,
        })

    return attachments


def parse_email(msg: Message) -> Dict[str, Any]:
    """
    Parse an email.message.Message into a structured dict.

    Returns:
        {
            "subject": str,
            "sender": str,
            "sender_name": str,
            "date_str": str,
            "body_text": str,
            "attachments": [
                {"filename": str, "content_type": str, "data": bytes}
            ],
        }
    """
    try:
        raw_subject = msg.get("Subject", "")
        subject = _decode_header_value(raw_subject)

        raw_from = msg.get("From", "")
        sender_name, sender_addr = parseaddr(raw_from)
        sender_name = _decode_header_value(sender_name)

        date_str = msg.get("Date", "")
        body_text = _get_text_body(msg)
        attachments = _get_attachments(msg)

        return {
            "subject": subject,
            "sender": sender_addr,
            "sender_name": sender_name,
            "date_str": date_str,
            "body_text": body_text,
            "attachments": attachments,
        }
    except Exception:
        # Fail-safe: return as much as we can with empty defaults
        raw_from = msg.get("From", "")
        sender_name, sender_addr = parseaddr(raw_from)
        return {
            "subject": _decode_header_value(msg.get("Subject", "")),
            "sender": sender_addr,
            "sender_name": _decode_header_value(sender_name),
            "date_str": msg.get("Date", ""),
            "body_text": "",
            "attachments": [],
        }
