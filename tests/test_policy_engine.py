"""Tests for PolicyEngine and PolicyLoader."""

import pytest
from pydantic import BaseModel

from core.policy.engine import (
    PolicyEngine,
    RoutingResult,
    _get_by_path,
    _make_context,
    _match_condition,
)
from core.policy.loader import PolicyLoader


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class FakeFields(BaseModel):
    issue_type: str = "unknown"
    severity: str = "low"
    account_id: str = ""
    email: str = ""
    company_name: str = ""
    plan: str = ""


@pytest.fixture
def engine():
    return PolicyEngine()


@pytest.fixture
def loader():
    return PolicyLoader()


# ---------------------------------------------------------------------------
# Context / path helpers
# ---------------------------------------------------------------------------

def test_get_by_path():
    ctx = {"a": {"b": {"c": 42}}}
    assert _get_by_path(ctx, "a.b.c") == 42
    assert _get_by_path(ctx, "a.b.x") is None
    assert _get_by_path(ctx, "missing") is None


def test_make_context_with_model():
    fields = FakeFields(issue_type="login_failure", account_id="ACC-123")
    ctx = _make_context(fields, "hello world")
    assert ctx["original_text"] == "hello world"
    assert ctx["original_text_length"] == 11
    assert ctx["extracted_fields"]["issue_type"] == "login_failure"


def test_make_context_with_dict():
    ctx = _make_context({"foo": "bar"}, "text")
    assert ctx["extracted_fields"]["foo"] == "bar"


# ---------------------------------------------------------------------------
# Condition evaluator
# ---------------------------------------------------------------------------

def test_match_equals():
    ctx = {"extracted_fields": {"issue_type": "refund_request"}}
    assert _match_condition(ctx, {"path": "extracted_fields.issue_type", "op": "equals", "value": "refund_request"})
    assert not _match_condition(ctx, {"path": "extracted_fields.issue_type", "op": "equals", "value": "login_failure"})


def test_match_not_equals():
    ctx = {"extracted_fields": {"issue_type": "refund_request"}}
    assert _match_condition(ctx, {"path": "extracted_fields.issue_type", "op": "not_equals", "value": "login_failure"})


def test_match_contains():
    ctx = {"original_text": "hello world"}
    assert _match_condition(ctx, {"path": "original_text", "op": "contains", "value": "world"})
    assert not _match_condition(ctx, {"path": "original_text", "op": "contains", "value": "foo"})


def test_match_contains_any():
    ctx = {"original_text": "关闭自动续费"}
    assert _match_condition(ctx, {"path": "original_text", "op": "contains_any", "values": ["关闭", "退款"]})
    assert not _match_condition(ctx, {"path": "original_text", "op": "contains_any", "values": ["退款", "退费"]})


def test_match_in():
    ctx = {"extracted_fields": {"severity": "high"}}
    assert _match_condition(ctx, {"path": "extracted_fields.severity", "op": "in", "values": ["high", "critical"]})
    assert not _match_condition(ctx, {"path": "extracted_fields.severity", "op": "in", "values": ["low"]})


def test_match_not_in():
    ctx = {"extracted_fields": {"severity": "low"}}
    assert _match_condition(ctx, {"path": "extracted_fields.severity", "op": "not_in", "values": ["high", "critical"]})


def test_match_is_empty():
    ctx = {"extracted_fields": {"account_id": ""}}
    assert _match_condition(ctx, {"path": "extracted_fields.account_id", "op": "is_empty"})
    assert not _match_condition(ctx, {"path": "extracted_fields.account_id", "op": "is_not_empty"})


def test_match_and():
    ctx = {"extracted_fields": {"account_id": "", "email": "a@b.com"}}
    cond = {
        "and": [
            {"path": "extracted_fields.account_id", "op": "is_empty"},
            {"path": "extracted_fields.email", "op": "is_not_empty"},
        ]
    }
    assert _match_condition(ctx, cond)


def test_match_numeric():
    ctx = {"original_text_length": 15}
    assert _match_condition(ctx, {"path": "original_text_length", "op": "<", "value": 20})
    assert _match_condition(ctx, {"path": "original_text_length", "op": ">=", "value": 10})
    assert not _match_condition(ctx, {"path": "original_text_length", "op": "<", "value": 10})


def test_match_always():
    assert _match_condition({}, {"op": "always"})


# ---------------------------------------------------------------------------
# PolicyLoader
# ---------------------------------------------------------------------------

def test_loader_load_all(loader: PolicyLoader):
    policies = loader.load_all()
    assert "routing_policy" in policies
    assert "severity_policy" in policies
    assert "approval_policy" in policies
    assert "risk_policy" in policies
    assert "reply_policy" in policies


def test_loader_caching(loader: PolicyLoader):
    p1 = loader.load("routing_policy.yaml")
    p2 = loader.load("routing_policy.yaml")
    assert p1 is p2


def test_loader_reload(loader: PolicyLoader):
    p1 = loader.load("routing_policy.yaml")
    p2 = loader.load("routing_policy.yaml", reload=True)
    # after reload, may be same object if file unchanged; structure must match
    assert p1["version"] == p2["version"]


# ---------------------------------------------------------------------------
# PolicyEngine — severity
# ---------------------------------------------------------------------------

def test_severity_high(engine: PolicyEngine):
    fields = FakeFields()
    assert engine.determine_severity(fields, "影响订单，系统不可用 urgent") == "high"


def test_severity_medium(engine: PolicyEngine):
    fields = FakeFields()
    assert engine.determine_severity(fields, "部分用户受影响 持续两小时") == "medium"


def test_severity_low_default(engine: PolicyEngine):
    fields = FakeFields()
    assert engine.determine_severity(fields, "普通咨询建议") == "low"


def test_severity_highest_wins(engine: PolicyEngine):
    # contains both medium and high keywords
    fields = FakeFields()
    assert engine.determine_severity(fields, "持续两小时 且 系统不可用") == "high"


# ---------------------------------------------------------------------------
# PolicyEngine — risk
# ---------------------------------------------------------------------------

def test_risk_refund(engine: PolicyEngine):
    fields = FakeFields(issue_type="refund_request")
    assert engine.assess_risk(fields, "") == "高"


def test_risk_safe(engine: PolicyEngine):
    fields = FakeFields(issue_type="login_failure", account_id="ACC-123")
    assert engine.assess_risk(fields, "login issue") == "低"


def test_risk_weak_identity(engine: PolicyEngine):
    fields = FakeFields(account_id="", email="a@b.com")
    assert engine.assess_risk(fields, "") == "中"


# ---------------------------------------------------------------------------
# PolicyEngine — routing
# ---------------------------------------------------------------------------

def test_routing_unknown_issue_type(engine: PolicyEngine):
    fields = FakeFields(issue_type="unknown", account_id="ACC-123")
    r = engine.determine_routing(fields, "some text here that is long enough to avoid short text block")
    assert r.path == "approval"
    assert "无法识别" in r.reason


def test_routing_unknown_issue_type_no_identity(engine: PolicyEngine):
    fields = FakeFields(issue_type="unknown")
    r = engine.determine_routing(fields, "some text here that is long enough to avoid short text block")
    assert r.path == "block"
    assert "无法识别" in r.reason


def test_routing_text_too_short(engine: PolicyEngine):
    fields = FakeFields(issue_type="login_failure", account_id="ACC-123")
    r = engine.determine_routing(fields, "short")
    assert r.path == "block"
    assert "过短" in r.reason


def test_routing_missing_account_no_identity(engine: PolicyEngine):
    fields = FakeFields(issue_type="login_failure")
    r = engine.determine_routing(fields, "this is a longer text without any identity clues")
    assert r.path == "block"
    assert "无法定位客户" in r.reason


def test_routing_weak_identity(engine: PolicyEngine):
    fields = FakeFields(issue_type="login_failure", account_id="", email="a@b.com")
    r = engine.determine_routing(fields, "this is a longer text with email")
    assert r.path == "approval"
    assert "弱身份" in r.reason


def test_routing_refund(engine: PolicyEngine):
    fields = FakeFields(issue_type="refund_request", account_id="ACC-123")
    r = engine.determine_routing(fields, "this is a request for refund from our billing team")
    assert r.path == "approval"
    assert "退款" in r.reason


def test_routing_high_severity(engine: PolicyEngine):
    fields = FakeFields(issue_type="login_failure", severity="high", account_id="ACC-123")
    r = engine.determine_routing(fields, "our system is down and this is urgent for all users")
    assert r.path == "approval"
    assert "severity" in r.reason or "严重" in r.reason


def test_routing_auto_execute(engine: PolicyEngine):
    fields = FakeFields(issue_type="login_failure", severity="low", account_id="ACC-123")
    r = engine.determine_routing(fields, "this is a sufficiently long text for safe execution")
    assert r.path == "auto_execute"
    assert "自动执行" in r.reason


# ---------------------------------------------------------------------------
# PolicyEngine — approval detail
# ---------------------------------------------------------------------------

def test_approval_refund(engine: PolicyEngine):
    fields = FakeFields(issue_type="refund_request")
    a = engine.check_approval(fields, "")
    assert a.approval_required is True
    assert "财务主管" in a.required_reviewers


def test_approval_high_severity(engine: PolicyEngine):
    fields = FakeFields(severity="high")
    a = engine.check_approval(fields, "")
    assert a.approval_required is True
    assert "值班主管" in a.required_reviewers


def test_approval_no_trigger(engine: PolicyEngine):
    fields = FakeFields(issue_type="login_failure", severity="low", account_id="ACC-123")
    a = engine.check_approval(fields, "normal text")
    assert a.approval_required is False
