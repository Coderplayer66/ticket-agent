"""
Merge policy configuration for rule-based vs LLM-extracted fields.

This module contains *only* declarative configuration — no runtime logic.
The actual merge engine lives elsewhere (e.g. api/llm_extractor.py) and
consumes these tables to decide how to combine two field snapshots.
"""
from typing import Any, Dict, List, Literal

# ========== enums ==========

ISSUE_TYPE_ENUM: List[str] = [
    "login_issue",
    "billing_issue",
    "bug_report",
    "feature_request",
    "account_access",
    "payment_failed",
    "other",
]

PRODUCT_AREA_ENUM: List[str] = [
    "auth",
    "billing",
    "dashboard",
    "api",
    "mobile",
    "other",
]

# ========== strategy definitions ==========

SEVERITY_ORDER: List[str] = ["low", "medium", "high", "critical"]

MergeStrategyType = Literal[
    "llm_preferred",
    "max",
    "union",
    "union_with_verification",
    "llm_only",
]

# Per-field merge policy.
#  - llm_preferred   : use LLM value if confidence >= min_confidence, else fall back to rule
#  - max             : take the "more severe" value (severity ordering)
#  - union           : concatenate / deduplicate two lists
#  - union_with_verification : union then require a second validation step
#  - llm_only        : unconditionally adopt the LLM result

MERGE_POLICY: Dict[str, Dict[str, Any]] = {
    "issue_type": {
        "strategy": "llm_preferred",
        "min_confidence": 0.7,
        "allowed_values": ISSUE_TYPE_ENUM,
    },
    "severity": {
        "strategy": "llm_preferred",
        "min_confidence": 0.7,
        "description": "Only override rule severity when LLM is highly confident",
    },
    "product_area": {
        "strategy": "llm_preferred",
        "min_confidence": 0.6,
        "allowed_values": PRODUCT_AREA_ENUM,
    },
    "identity_clues": {
        "strategy": "union_with_verification",
        "description": "合并 rule 和 LLM 的线索列表，但需二次验证",
    },
    "missing_fields": {
        "strategy": "union",
        "description": "合并 rule 和 LLM 判定的缺失字段列表",
    },
    "issue_summary": {
        "strategy": "llm_only",
        "description": "摘要类文本完全由 LLM 生成",
    },
    "evidence_summary": {
        "strategy": "llm_only",
        "description": "证据摘要完全由 LLM 生成",
    },
}

# backward-compatible alias
MERGE_POLICIES = MERGE_POLICY
