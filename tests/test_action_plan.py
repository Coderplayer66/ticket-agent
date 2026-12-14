"""
Tests for the agent-product layer: ActionPlan, Blockers, and plan-driven execute.
"""
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import case_service  # noqa: E402
from action_planner import build_action_plan, render_recommended_action  # noqa: E402
from blocker_builder import build_blockers  # noqa: E402
from core.state.case_state import (  # noqa: E402
    Blocker, Decision, ExtractedFields, ReplyDraft, reset_store,
)


# ------------------------------------------------------------------ ActionPlan

def test_plan_has_two_steps_with_stable_ids():
    fields = ExtractedFields(
        issue_type="dashboard_issue",
        severity="low",
        account_id="ACC-1",
        issue_summary="s",
    )
    plan = build_action_plan(fields, case_id="r-1")
    assert len(plan.steps) == 2
    assert plan.steps[0].action == "create_ticket"
    assert plan.steps[1].action == "notify_team"
    for step in plan.steps:
        assert step.step_id  # always populated
        assert step.adapter  # always populated


def test_plan_confidence_drops_on_disagreement():
    fields = ExtractedFields(
        issue_type="dashboard_issue", severity="low",
        account_id="ACC-1", issue_summary="s",
    )
    agree = build_action_plan(fields, "r", llm_advice={"agreement": "agree"})
    disagree = build_action_plan(fields, "r", llm_advice={"agreement": "disagree"})
    assert agree.confidence > disagree.confidence


def test_plan_requires_fields_surfaces_missing_account():
    fields = ExtractedFields(issue_type="dashboard_issue", severity="low")
    plan = build_action_plan(fields, "r")
    assert "account_id" in plan.requires_fields


def test_plan_notify_step_references_ticket_id_placeholder():
    fields = ExtractedFields(issue_type="dashboard_issue", severity="low",
                              account_id="ACC-1")
    plan = build_action_plan(fields, "r")
    notify = plan.steps[1]
    assert notify.payload.get("ticket_id") == "${steps.create_ticket.ticket_id}"


def test_refund_plan_surfaces_human_checkpoints():
    fields = ExtractedFields(
        issue_type="refund_request",
        severity="high",
        account_id="ACC-1",
    )
    plan = build_action_plan(fields, "r")
    assert plan.plan_type == "financial_review"
    assert plan.human_checkpoints


def test_low_risk_reply_adds_send_customer_reply_step(monkeypatch):
    monkeypatch.setenv("REPLY_ADAPTER", "reply_mock")
    fields = ExtractedFields(
        issue_type="dashboard_issue",
        severity="low",
        account_id="ACC-1",
        issue_summary="dashboard data delay",
    )
    reply = ReplyDraft(
        enabled=True,
        mode="rag_reply",
        body="reply",
        subject="subj",
        confidence=0.82,
        requires_human_review=False,
    )
    plan = build_action_plan(fields, "r", reply_draft=reply)
    assert plan.steps[-1].action == "send_customer_reply"
    assert plan.steps[-1].adapter == "reply_mock"


# ------------------------------------------------------------------- Blockers

def test_no_blockers_when_auto_execute():
    fields = ExtractedFields(issue_type="dashboard_issue", severity="low",
                              account_id="ACC-1")
    decision = Decision(path="auto_execute")
    assert build_blockers(fields, decision) == []


def test_missing_account_id_is_block_severity():
    fields = ExtractedFields(
        issue_type="dashboard_issue", severity="low",
        missing_fields=["account_id", "customer_name"],
    )
    decision = Decision(path="approval")
    blockers = build_blockers(fields, decision)
    acc = [b for b in blockers if b.field == "account_id"]
    assert acc and acc[0].severity == "block"


def test_llm_divergence_becomes_warn_blocker():
    fields = ExtractedFields(issue_type="dashboard_issue", severity="low",
                              account_id="ACC-1")
    decision = Decision(
        path="approval",
        llm_advice={
            "agreement": "disagree",
            "forced_approval": True,
            "divergences": [{"field": "severity", "rule_value": "low", "llm_value": "high"}],
        },
    )
    blockers = build_blockers(fields, decision)
    div = [b for b in blockers if b.code == "llm_divergence"]
    assert div and div[0].severity == "warn"


def test_block_path_always_has_at_least_one_block_item():
    fields = ExtractedFields(issue_type="dashboard_issue", severity="low",
                              account_id="ACC-1")
    decision = Decision(path="block", reason="人工拒绝")
    blockers = build_blockers(fields, decision)
    assert any(b.severity == "block" for b in blockers)


# -------------------------------------------------------- plan-driven execute

class _StubAdapter:
    """Records calls and returns success. Implements BaseAdapter protocol."""
    name = "mock"

    def __init__(self):
        self.calls = []

    def execute(self, request):
        self.calls.append(request)
        from core.adapters.base import AdapterResponse
        if request.action == "create_ticket":
            return AdapterResponse(success=True, adapter_name="mock",
                                   result={"ticket_id": "T-42"}, latency_ms=5)
        if request.action == "notify_team":
            return AdapterResponse(success=True, adapter_name="mock",
                                   result={"notification_id": "N-99"}, latency_ms=3)
        if request.action == "send_customer_reply":
            return AdapterResponse(success=True, adapter_name="mock",
                                   result={"reply_id": "R-77"}, latency_ms=2)
        return AdapterResponse(success=False, adapter_name="mock",
                               error=f"unknown action {request.action}")


def _analyze_auto_case():
    """Build a happy-path case that would auto_execute (low severity,
    ACC present, known issue_type)."""
    reset_store()
    def _stub_extract(email_text, subject="", attachments=None):
        extracted = {
            "issue_type": {"value": "dashboard_issue", "source": "rule"},
            "severity": {"value": "low", "source": "merged"},
        }
        raw_rule = {
            "issue_type": {"value": "dashboard_issue", "source": "rule"},
            "severity": {"value": "low", "source": "rule"},
        }
        raw_llm = {
            "issue_type": {"value": "dashboard_issue", "source": "llm"},
            "severity": {"value": "low", "source": "llm"},
        }
        return extracted, raw_rule, raw_llm, []
    with patch.object(case_service.extraction_service, "extract", side_effect=_stub_extract):
        return case_service.analyze_case(
            email_text="仪表盘好慢，account_id: ACC-1，我是 张三",
            subject="slow",
        )


def test_execute_consumes_plan_steps_in_order(monkeypatch):
    monkeypatch.setenv("AGENT_EXECUTION_MODE", "autonomous")
    state = _analyze_auto_case()
    assert state.decision.action_plan is not None
    assert state.decision.path == "auto_execute"

    stub = _StubAdapter()
    with patch("case_service.create_default_registry") as reg:
        reg.return_value.get.return_value = stub
        result = case_service.execute_case(state.run_id)

    assert result.execution_state.status == "executed"
    assert [r.action for r in stub.calls] == ["create_ticket", "notify_team", "send_customer_reply"]
    # placeholder resolution: notify payload should contain actual ticket_id
    assert stub.calls[1].payload["ticket_id"] == "T-42"
    assert result.execution_state.ticket_id == "T-42"
    assert result.execution_state.notification_id == "N-99"
    assert result.execution_state.reply_id == "R-77"


def test_execute_is_idempotent_on_double_call(monkeypatch):
    monkeypatch.setenv("AGENT_EXECUTION_MODE", "autonomous")
    state = _analyze_auto_case()
    stub = _StubAdapter()
    with patch("case_service.create_default_registry") as reg:
        reg.return_value.get.return_value = stub
        case_service.execute_case(state.run_id)
        case_service.execute_case(state.run_id)  # second call should short-circuit
    # Only one full run's worth of adapter calls
    assert len(stub.calls) == 3


def test_execute_is_blocked_in_assisted_mode(monkeypatch):
    monkeypatch.setenv("AGENT_EXECUTION_MODE", "assisted")
    state = _analyze_auto_case()
    stub = _StubAdapter()
    with patch("case_service.create_default_registry") as reg:
        reg.return_value.get.return_value = stub
        result = case_service.execute_case(state.run_id)
    assert result.execution_state.status == "blocked"
    assert "assisted" in result.execution_state.message
    assert stub.calls == []


def test_execute_runs_in_autonomous_mode(monkeypatch):
    monkeypatch.setenv("AGENT_EXECUTION_MODE", "autonomous")
    state = _analyze_auto_case()
    stub = _StubAdapter()
    with patch("case_service.create_default_registry") as reg:
        reg.return_value.get.return_value = stub
        result = case_service.execute_case(state.run_id)
    assert result.execution_state.status == "executed"
    assert len(stub.calls) == 3


def test_recommended_action_is_plan_summary():
    fields = ExtractedFields(issue_type="dashboard_issue", severity="low",
                              account_id="ACC-1")
    plan = build_action_plan(fields, "r")
    label = render_recommended_action(plan)
    assert "create_ticket" in label and "notify_team" in label
