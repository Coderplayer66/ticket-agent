"""
Complaint pre-filtering before AI analysis.
Uses keyword matching in both English and Chinese to avoid wasting API quota
on non-complaint emails (marketing, notifications, newsletters).

Returns:
    True  → likely a complaint/after-sales email → send to AI
    False → likely not a complaint → skip AI, archive or log only
"""

from __future__ import annotations

import re
from typing import Set

# English complaint keywords (e-commerce + B2B SaaS technical support)
_ENGLISH_KEYWORDS: Set[str] = {
    # e-commerce
    "refund", "return", "exchange", "complaint", "dispute", "chargeback",
    "damaged", "defective", "broken", "missing", "wrong item", "not received",
    "late delivery", "shipping issue", "poor quality", "unhappy", "disappointed",
    "cancel order", "order issue", "payment problem", "fraud", "scam",
    # B2B SaaS technical support
    "502", "503", "504", "500", "timeout", "gateway", "outage", "down",
    "not working", "broken", "api error", "connection refused", "failed",
    "urgent", "critical", "p0", "incident", "cannot login", "unable to",
    "error", "exception", "crash", "issue", "problem", "bug", "stuck",
}

# Chinese complaint keywords (e-commerce + B2B SaaS technical support)
_CHINESE_KEYWORDS: Set[str] = {
    # e-commerce
    "退款", "退货", "换货", "投诉", "纠纷", "拒付", "损坏", "破损",
    "缺货", "发错", "未收到", "延迟", "物流问题", "质量问题", "不满意", "失望",
    "取消订单", "订单问题", "支付问题", "诈骗", "假货", "维权", "售后",
    "客服", "赔偿", "补发", "差评", "一星", "投诉商家", "平台问题",
    # B2B SaaS technical support
    "故障", "宕机", "报错", "错误", "异常", "超时", "接口", "无法访问",
    "登录失败", "无法登录", "系统不可用", "紧急", "影响订单", "无法使用",
    "接口报错", "网关", "502", "504", "503", "api", "崩溃", "卡住",
    "问题", "求助", "紧急处理", "影响业务", "全部失败", "服务异常",
}

# Negative sentiment indicators (language-agnostic)
_NEGATIVE_INDICATORS: Set[str] = {
    "?!", "!!", "???", "not acceptable", "unacceptable", "terrible",
    "worst", "awful", "horrible", "ridiculous", "outrageous",
    " unacceptable", "无法接受", "太差", "垃圾", "坑人", "欺骗",
}


def is_complaint_email(subject: str, body: str) -> bool:
    """Determine if an email is likely a customer complaint.

    Args:
        subject: Email subject line.
        body: Email body text (should already be cleaned).

    Returns:
        True if the email should be processed as a complaint.
    """
    text = f"{subject} {body}".lower()

    # Check English keywords
    for kw in _ENGLISH_KEYWORDS:
        if kw in text:
            return True

    # Check Chinese keywords
    for kw in _CHINESE_KEYWORDS:
        if kw in text:
            return True

    # Check negative sentiment indicators
    for indicator in _NEGATIVE_INDICATORS:
        if indicator in text:
            return True

    # Check for exclamation density (≥3 exclamations suggests frustration)
    if text.count("!") >= 3 or text.count("！") >= 3:
        return True

    # Check for multiple question marks (confusion/anger)
    if "??" in text or "？？" in text:
        return True

    return False


def get_match_reason(subject: str, body: str) -> str:
    """Return the matching keyword for logging/debugging."""
    text = f"{subject} {body}".lower()
    for kw in _ENGLISH_KEYWORDS | _CHINESE_KEYWORDS | _NEGATIVE_INDICATORS:
        if kw in text:
            return f"matched: {kw}"
    if text.count("!") >= 3 or text.count("！") >= 3:
        return "matched: high_exclamation_count"
    if "??" in text or "？？" in text:
        return "matched: multiple_question_marks"
    return "no_match"
