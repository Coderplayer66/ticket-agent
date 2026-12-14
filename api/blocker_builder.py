"""
Blockers — concrete, structured "why not auto_execute" list.

Every reason we don't auto-execute becomes one Blocker item with:
    - a machine-readable `code` so the UI can render the right widget
    - a human-readable `label` for the reviewer
    - `severity` level (info < warn < block)
    - optional `field` for missing-field blockers
    - optional `details` carrying context (divergence payload, rule name, etc.)

Reviewers see these as a checklist. Clearing all block-severity items + hitting
"approve" is the happy path.
"""
from typing import List, Optional

from core.state.case_state import Blocker, Decision, ExtractedFields


def build_blockers(
    fields: ExtractedFields,
    decision: Decision,
) -> List[Blocker]:
    """
    Compute blockers *after* the decision path has been resolved. If path is
    already auto_execute, this returns [] (nothing blocks).
    """
    if decision.path == "auto_execute":
        return []

    blockers: List[Blocker] = []

    # --- missing fields ---
    for field in fields.missing_fields or []:
        blockers.append(Blocker(
            code="missing_field",
            label=f"缺少字段：{field}",
            severity="block" if field == "account_id" else "warn",
            field=field,
        ))

    # --- LLM-vs-rules divergence ---
    advice = decision.llm_advice or {}
    if advice.get("agreement") == "disagree" and advice.get("forced_approval"):
        for div in advice.get("divergences", []):
            blockers.append(Blocker(
                code="llm_divergence",
                label=(
                    f"LLM 与规则对 {div['field']} 判断分歧："
                    f"规则={div['rule_value']} / LLM={div['llm_value']}"
                ),
                severity="warn",
                details=div,
            ))

    # --- risk / severity gates ---
    if decision.is_high_risk:
        for reason in decision.high_risk_reasons or []:
            blockers.append(Blocker(
                code="high_risk",
                label=f"高风险信号：{reason}",
                severity="warn",
                details={"reason": reason},
            ))

    # --- unknown issue_type ---
    if fields.issue_type == "unknown":
        blockers.append(Blocker(
            code="unclassified",
            label="无法识别 issue_type，需人工判断",
            severity="block",
            field="issue_type",
        ))

    # --- explicit block path ---
    if decision.path == "block":
        # ensure there is always at least one "block" level item for UI
        if not any(b.severity == "block" for b in blockers):
            blockers.append(Blocker(
                code="path_blocked",
                label=decision.reason or "路径被规则阻断",
                severity="block",
                details={"path": decision.path},
            ))

    return blockers
