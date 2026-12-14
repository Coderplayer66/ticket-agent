"""PDF text extraction for ticket attachments."""
import io
from typing import List, Optional

import pdfplumber

MAX_CHARS_PER_PDF = 2000
MAX_TOTAL_CHARS = 4000


def extract_text_from_pdf_bytes(pdf_bytes: bytes, filename: str = "") -> str:
    """
    Extract text from raw PDF bytes.

    Returns the extracted text or an empty string on failure (never raises).
    """
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            pages_text: List[str] = []
            for page_num, page in enumerate(pdf.pages, start=1):
                text = page.extract_text()
                if text:
                    pages_text.append(f"[第{page_num}页]\n{text.strip()}")

            if not pages_text:
                return ""

            full_text = "\n\n".join(pages_text)

            if len(full_text) > MAX_CHARS_PER_PDF:
                full_text = (
                    full_text[:MAX_CHARS_PER_PDF]
                    + f"\n\n[内容过长，已截断。原始长度：{len(full_text)} 字符]"
                )
            return full_text

    except Exception as e:
        print(f"[PDF提取失败] 文件: {filename}, 错误: {e}")
        return ""


def build_attachment_summary(attachments: List[dict]) -> str:
    """
    Merge multiple attachments' extracted_text into a single string for the
    ``{attachment_text}`` prompt slot.

    Parameters
    ----------
    attachments : list[dict]
        Each dict must contain ``filename`` and ``extracted_text`` keys.
    """
    if not attachments:
        return "（无附件）"

    parts: List[str] = []
    total_chars = 0

    for attachment in attachments:
        filename = attachment.get("filename", "未知文件")
        text = attachment.get("extracted_text", "")

        if not text:
            parts.append(
                f"--- 附件：{filename} ---\n（无法提取文字，可能是图片或加密 PDF）"
            )
            continue

        if total_chars + len(text) > MAX_TOTAL_CHARS:
            remaining = MAX_TOTAL_CHARS - total_chars
            if remaining > 100:
                text = text[:remaining] + "\n[因总长度限制，此附件内容已截断]"
            else:
                parts.append(
                    f"--- 附件：{filename} ---\n（总附件内容已达上限，此文件未显示）"
                )
                break

        parts.append(f"--- 附件：{filename} ---\n{text}")
        total_chars += len(text)

    return "\n\n".join(parts)
