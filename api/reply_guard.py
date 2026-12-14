"""
Reply safety guard.

Runs a lightweight policy check over customer-facing reply drafts and decides
whether the system may auto-send them or must downgrade to human review.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from core.policy.loader import PolicyLoader


@dataclass
class ReplySafetyResult:
    safe_to_send: bool
    reasons: List[str] = field(default_factory=list)


_loader = PolicyLoader()


def review_reply_text(reply_text: str) -> ReplySafetyResult:
    if not reply_text.strip():
        return ReplySafetyResult(
            safe_to_send=False,
            reasons=["回复正文为空，不能自动发送。"],
        )

    reasons: List[str] = []
    lowered = reply_text.lower()
    policy = _loader.load("reply_policy.yaml", reload=True)
    rules = policy.get("rules", []) if isinstance(policy, dict) else []
    for rule in rules:
        label = rule.get("name", "unknown")
        patterns = rule.get("patterns", [])
        if any(str(token).lower() in lowered for token in patterns):
            reasons.append(f"检测到敏感回复内容：{label}")

    return ReplySafetyResult(
        safe_to_send=not reasons,
        reasons=reasons,
    )
