"""
PolicyEngine — executes YAML-defined policies against a CaseState-like context.

Public API:
    engine = PolicyEngine()
    engine.determine_routing(fields, original_text) -> RoutingResult
    engine.check_approval(fields, original_text) -> ApprovalResult
    engine.determine_severity(fields, original_text) -> str
    engine.assess_risk(fields, original_text) -> str
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.policy.loader import PolicyLoader


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_by_path(context: Dict[str, Any], path: str) -> Any:
    """Walk a dotted path like 'extracted_fields.issue_type'.
    Returns None if any segment is missing.
    """
    cur: Any = context
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _make_context(fields: Any, original_text: str) -> Dict[str, Any]:
    """Build a flat context dict that policy rules can reference via dot-path."""
    ctx: Dict[str, Any] = {
        "original_text": original_text,
        "original_text_length": len(original_text),
    }
    # fields may be a pydantic model or a dict
    if hasattr(fields, "model_dump"):
        ctx["extracted_fields"] = fields.model_dump()
    elif isinstance(fields, dict):
        ctx["extracted_fields"] = fields
    else:
        ctx["extracted_fields"] = {}
    return ctx


# ---------------------------------------------------------------------------
# Condition evaluator
# ---------------------------------------------------------------------------

def _match_condition(ctx: Dict[str, Any], condition: Any) -> bool:
    """Evaluate a single policy condition against context.

    Supported ops:
        equals, not_equals,
        contains, contains_any,
        in, not_in,
        is_empty, is_not_empty,
        >=, <,
        always,
        and (list of conditions, all must pass)
    """
    if not isinstance(condition, dict):
        return bool(condition)

    # logical AND
    if "and" in condition:
        sub_conditions = condition["and"]
        if isinstance(sub_conditions, list):
            return all(_match_condition(ctx, sc) for sc in sub_conditions)
        return bool(sub_conditions)

    path = condition.get("path")
    op = condition.get("op", "equals")
    raw_value = _get_by_path(ctx, path) if path else None

    # normalize value to string for most ops
    value = raw_value if raw_value is not None else ""

    if op == "always":
        return True

    if op == "equals":
        return value == condition["value"]

    if op == "not_equals":
        return value != condition["value"]

    if op == "contains":
        needle = condition["value"]
        haystack = str(value)
        return needle in haystack

    if op == "contains_any":
        needles = condition.get("values", [])
        haystack = str(value)
        return any(n in haystack for n in needles)

    if op == "in":
        return value in condition.get("values", [])

    if op == "not_in":
        return value not in condition.get("values", [])

    if op == "is_empty":
        return value in (None, "", [], {})

    if op == "is_not_empty":
        return value not in (None, "", [], {})

    if op == ">=":
        try:
            return float(value) >= float(condition["value"])
        except (TypeError, ValueError):
            return False

    if op == "<":
        try:
            return float(value) < float(condition["value"])
        except (TypeError, ValueError):
            return False

    # unknown op → treat as false (fail-safe)
    return False


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

@dataclass
class RoutingResult:
    path: str = "block"
    recommended_action: str = "request_more_info"
    risk_level: str = "中"
    reason: str = ""
    matched_rule: str = ""


@dataclass
class ApprovalResult:
    approval_required: bool = False
    reason: str = ""
    matched_rule: str = ""
    required_reviewers: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class PolicyEngine:
    """Execute all policies against extracted fields + original text."""

    def __init__(self, loader: Optional[PolicyLoader] = None):
        self._loader = loader or PolicyLoader()
        self._policies: Dict[str, Any] = {}
        self._refresh()

    def _refresh(self) -> None:
        self._policies = self._loader.load_all(reload=True)

    # ------------------------------------------------------------------
    # Severity
    # ------------------------------------------------------------------
    def determine_severity(self, fields: Any, original_text: str) -> str:
        policy = self._policies.get("severity_policy", {})
        levels = policy.get("levels", [])
        tie_breaker = policy.get("tie_breaker", "highest")
        default_level = policy.get("default_level", "low")

        ctx = _make_context(fields, original_text)

        # collect all matched levels with their scores
        matched: List[Tuple[str, int]] = []
        score_map = policy.get("score_map", {"high": 3, "medium": 2, "low": 1})

        for level in levels:
            cond = level.get("condition")
            if cond is None:
                continue
            if _match_condition(ctx, cond):
                name = level.get("name", default_level)
                score = score_map.get(name, 1)
                matched.append((name, score))

        if not matched:
            return default_level

        if tie_breaker == "highest":
            matched.sort(key=lambda x: x[1], reverse=True)

        return matched[0][0]

    # ------------------------------------------------------------------
    # Risk
    # ------------------------------------------------------------------
    def assess_risk(self, fields: Any, original_text: str) -> str:
        policy = self._policies.get("risk_policy", {})
        risk_levels = policy.get("risk_levels", [])
        default_level = policy.get("default_level", "低")
        tie_breaker = policy.get("tie_breaker", "highest")

        ctx = _make_context(fields, original_text)

        # risk level order: 高 > 中 > 低
        order = {"高": 3, "中": 2, "低": 1}
        matched: List[Tuple[str, int]] = []

        for level in risk_levels:
            triggers = level.get("triggers", [])
            for trigger in triggers:
                cond = trigger.get("condition")
                if cond is None:
                    continue
                if _match_condition(ctx, cond):
                    name = level.get("name", default_level)
                    matched.append((name, order.get(name, 0)))
                    break  # one trigger is enough for this level

        if not matched:
            return default_level

        if tie_breaker == "highest":
            matched.sort(key=lambda x: x[1], reverse=True)

        return matched[0][0]

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------
    def determine_routing(self, fields: Any, original_text: str) -> RoutingResult:
        policy = self._policies.get("routing_policy", {})
        paths_meta = policy.get("paths", [])
        block_rules = policy.get("block_rules", [])
        approval_rules = policy.get("approval_rules", [])
        default_path = policy.get("default_path", "auto_execute")

        ctx = _make_context(fields, original_text)

        # helper to find path meta (paths may be a dict or a list)
        def _meta(path_name: str) -> Dict[str, Any]:
            if isinstance(paths_meta, dict):
                return paths_meta.get(path_name, {})
            for p in paths_meta:
                if isinstance(p, dict) and (p.get("name") == path_name or p.get("path") == path_name):
                    return p
            return {}

        # 1. block rules (highest priority)
        for rule in block_rules:
            cond = rule.get("condition")
            if cond and _match_condition(ctx, cond):
                meta = _meta("block")
                reason = rule.get("reason", "")
                return RoutingResult(
                    path="block",
                    recommended_action=meta.get("recommended_action", "request_more_info"),
                    risk_level=meta.get("risk_level", "中"),
                    reason=f"进入 block 路径：{reason}",
                    matched_rule=rule.get("name", ""),
                )

        # 2. approval rules
        for rule in approval_rules:
            cond = rule.get("condition")
            if cond and _match_condition(ctx, cond):
                meta = _meta("approval")
                reason = rule.get("reason", "")
                return RoutingResult(
                    path="approval",
                    recommended_action=meta.get("recommended_action", "review_and_confirm"),
                    risk_level=meta.get("risk_level", "高"),
                    reason=f"进入 approval 路径：{reason}，需人工审批",
                    matched_rule=rule.get("name", ""),
                )

        # 3. default → auto_execute
        meta = _meta(default_path)
        return RoutingResult(
            path=default_path,
            recommended_action=meta.get("recommended_action", "create_ticket + notify_team"),
            risk_level=meta.get("risk_level", "低"),
            reason="进入 auto_execute 路径：信息完整、无高风险意图，允许自动执行",
            matched_rule="default_safe",
        )

    # ------------------------------------------------------------------
    # Approval detail
    # ------------------------------------------------------------------
    def check_approval(self, fields: Any, original_text: str) -> ApprovalResult:
        policy = self._policies.get("approval_policy", {})
        triggers = policy.get("triggers", [])

        ctx = _make_context(fields, original_text)

        for trigger in triggers:
            cond = trigger.get("condition")
            if cond and _match_condition(ctx, cond):
                template = trigger.get("reason_template", "需要人工审批")
                # simple template substitution from ctx
                reason = template
                ef = ctx.get("extracted_fields", {})
                for key in ef:
                    placeholder = "{" + key + "}"
                    if placeholder in reason:
                        reason = reason.replace(placeholder, str(ef[key] or ""))

                return ApprovalResult(
                    approval_required=True,
                    reason=reason,
                    matched_rule=trigger.get("name", ""),
                    required_reviewers=trigger.get("required_reviewers", []),
                )

        return ApprovalResult(approval_required=False)
