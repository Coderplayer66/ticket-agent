"""
Tests for LLM-as-advisor: divergence detection and forced-approval behavior.

The core contract being verified:
    - LLM never *grants* auto-execute (rules decide path)
    - LLM disagreement on decision-load-bearing fields (issue_type/severity)
      + rules chose auto_execute => path is downgraded to approval
    - LLM agreement leaves path alone
    - No LLM output => no advice, no effect
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from llm_advice import compute_llm_advice, should_force_approval  # noqa: E402


def _env(issue_type: str = "", severity: str = "", source: str = "llm") -> dict:
    env = {}
    if issue_type:
        env["issue_type"] = {"value": issue_type, "source": source}
    if severity:
        env["severity"] = {"value": severity, "source": source}
    return env


def test_no_advice_when_neither_side_has_output():
    advice = compute_llm_advice({}, {})
    assert advice["agreement"] == "no_advice"
    assert not advice["divergences"]
    assert should_force_approval(advice, "auto_execute") is False


def test_rules_only_when_llm_empty():
    rule = _env(issue_type="refund_request", severity="high", source="rule")
    advice = compute_llm_advice(rule, {})
    assert advice["agreement"] == "rules_only"
    assert should_force_approval(advice, "auto_execute") is False


def test_llm_only_when_rules_empty():
    llm = _env(issue_type="billing_issue", severity="high")
    advice = compute_llm_advice({}, llm)
    assert advice["agreement"] == "llm_only"
    # llm_only does not force — rules didn't fire, we trust the rule default path
    assert should_force_approval(advice, "auto_execute") is False


def test_agreement_when_mapped_types_match():
    # billing_issue maps to refund_request in the legacy vocabulary
    rule = _env(issue_type="refund_request", severity="high", source="rule")
    llm = _env(issue_type="billing_issue", severity="high")
    advice = compute_llm_advice(rule, llm)
    assert advice["agreement"] == "agree"
    assert should_force_approval(advice, "auto_execute") is False


def test_severity_divergence_forces_approval():
    # Rules say low -> would auto_execute; LLM says high -> force approval
    rule = _env(issue_type="dashboard_issue", severity="low", source="rule")
    llm = _env(issue_type="dashboard_issue", severity="high")
    advice = compute_llm_advice(rule, llm)
    assert advice["agreement"] == "disagree"
    assert len(advice["divergences"]) == 1
    assert advice["divergences"][0]["field"] == "severity"
    assert should_force_approval(advice, "auto_execute") is True
    # But rules chose something other than auto_execute => we do not override
    assert should_force_approval(advice, "approval") is False
    assert should_force_approval(advice, "block") is False


def test_issue_type_divergence_forces_approval():
    rule = _env(issue_type="dashboard_issue", severity="low", source="rule")
    llm = _env(issue_type="refund_request", severity="low")
    advice = compute_llm_advice(rule, llm)
    assert advice["agreement"] == "disagree"
    assert any(d["field"] == "issue_type" for d in advice["divergences"])
    assert should_force_approval(advice, "auto_execute") is True


def test_critical_normalized_to_high():
    rule = _env(issue_type="api_timeout", severity="high", source="rule")
    llm = _env(issue_type="api_timeout", severity="critical")
    advice = compute_llm_advice(rule, llm)
    # critical -> high, so they agree
    assert advice["agreement"] == "agree"


def test_unknown_on_either_side_is_not_a_divergence():
    # Rule couldn't classify — LLM picking a type is not a "disagreement"
    rule = _env(issue_type="unknown", severity="low", source="rule")
    llm = _env(issue_type="billing_issue", severity="low")
    advice = compute_llm_advice(rule, llm)
    assert advice["agreement"] == "agree"


def test_advice_does_not_promote_block_or_approval_to_auto():
    """Key safety property: advice never upgrades a non-auto path."""
    rule = _env(issue_type="dashboard_issue", severity="high", source="rule")
    llm = _env(issue_type="dashboard_issue", severity="high")
    advice = compute_llm_advice(rule, llm)  # agree
    # Even on agreement, should_force_approval only *downgrades*, never promotes
    assert should_force_approval(advice, "block") is False
    assert should_force_approval(advice, "approval") is False
    assert should_force_approval(advice, "auto_execute") is False
