"""
LLM-as-advisor: compare LLM extraction against rule extraction and produce an
advisory signal. The rule layer still owns the decision; this module only
reports agreement/disagreement so the decision layer can force human review
when the two disagree on decision-load-bearing fields.

Contract:
    compute_llm_advice(raw_rule, raw_llm) -> dict with keys
        agreement: "agree" | "disagree" | "llm_only" | "rules_only" | "no_advice"
        divergences: List[{field, rule_value, llm_value, severity_of_divergence}]
        rule_snapshot: {issue_type, severity}
        llm_snapshot: {issue_type, severity}

Decision-load-bearing fields are `severity` and `issue_type` — a disagreement on
either is strong enough to warrant human review. Identity fields (account_id,
email) are *complementary* between sources (each can fill the other's gaps) so
they do not count as divergences.

LLM issue_type enum is mapped through the same table as in case_service so the
comparison is done in the legacy vocabulary.
"""
from typing import Any, Dict, List, Optional


_LLM_ISSUE_TYPE_MAP = {
    "login_issue": "login_failure",
    "billing_issue": "refund_request",
    "account_access": "login_failure",
    "payment_failed": "refund_request",
    "bug_report": "unknown",
    "feature_request": "unknown",
    "other": "unknown",
}

_SEV_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 2}


def _extract_from_envelope(env: Optional[Dict[str, Any]], key: str) -> str:
    if not env:
        return ""
    node = env.get(key) or {}
    value = node.get("value", "")
    if not isinstance(value, str):
        return ""
    return value


def _normalize_llm_issue_type(raw: str) -> str:
    if not raw:
        return ""
    return _LLM_ISSUE_TYPE_MAP.get(raw, raw)


def _normalize_severity(raw: str) -> str:
    if raw == "critical":
        return "high"
    return raw


def compute_llm_advice(
    raw_rule: Optional[Dict[str, Any]],
    raw_llm: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    # rule-side values
    rule_issue = _extract_from_envelope(raw_rule, "issue_type")
    rule_sev = _normalize_severity(_extract_from_envelope(raw_rule, "severity"))

    # llm-side values
    llm_issue_raw = _extract_from_envelope(raw_llm, "issue_type")
    llm_issue = _normalize_llm_issue_type(llm_issue_raw)
    llm_sev = _normalize_severity(_extract_from_envelope(raw_llm, "severity"))

    has_llm = bool(llm_issue_raw or llm_sev)
    has_rule = bool(rule_issue or rule_sev)

    if not has_llm and not has_rule:
        return {
            "agreement": "no_advice",
            "divergences": [],
            "rule_snapshot": {"issue_type": rule_issue, "severity": rule_sev},
            "llm_snapshot": {"issue_type": llm_issue, "severity": llm_sev},
        }
    if not has_llm:
        return {
            "agreement": "rules_only",
            "divergences": [],
            "rule_snapshot": {"issue_type": rule_issue, "severity": rule_sev},
            "llm_snapshot": {"issue_type": llm_issue, "severity": llm_sev},
        }
    if not has_rule:
        return {
            "agreement": "llm_only",
            "divergences": [],
            "rule_snapshot": {"issue_type": rule_issue, "severity": rule_sev},
            "llm_snapshot": {"issue_type": llm_issue, "severity": llm_sev},
        }

    divergences: List[Dict[str, Any]] = []

    # issue_type divergence — only count when both sides made a confident call
    if (
        rule_issue
        and rule_issue != "unknown"
        and llm_issue
        and llm_issue != "unknown"
        and rule_issue != llm_issue
    ):
        divergences.append({
            "field": "issue_type",
            "rule_value": rule_issue,
            "llm_value": llm_issue,
            "severity_of_divergence": "high",
        })

    # severity divergence — count when they disagree by >= 1 level
    if rule_sev and llm_sev and rule_sev != llm_sev:
        gap = abs(_SEV_ORDER.get(llm_sev, 0) - _SEV_ORDER.get(rule_sev, 0))
        if gap >= 1:
            divergences.append({
                "field": "severity",
                "rule_value": rule_sev,
                "llm_value": llm_sev,
                "severity_of_divergence": "high" if gap >= 2 else "medium",
            })

    agreement = "agree" if not divergences else "disagree"

    return {
        "agreement": agreement,
        "divergences": divergences,
        "rule_snapshot": {"issue_type": rule_issue, "severity": rule_sev},
        "llm_snapshot": {"issue_type": llm_issue, "severity": llm_sev},
    }


def should_force_approval(advice: Dict[str, Any], current_path: str) -> bool:
    """Divergence on decision-load-bearing fields + current path is auto_execute
    => force approval. Any other state is left untouched (rules decide)."""
    if current_path != "auto_execute":
        return False
    if advice.get("agreement") != "disagree":
        return False
    # Only high/medium severity divergences force — both already filtered in.
    return bool(advice.get("divergences"))
