import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from core.state.case_state import ExtractedFields
from reply_drafter import build_reply_draft
from reply_guard import review_reply_text


def test_low_risk_auto_execute_builds_rag_reply():
    fields = ExtractedFields(
        issue_type="dashboard_issue",
        severity="low",
        product_area="仪表盘",
        issue_summary="仪表盘数据延迟",
        account_id="ACC-1",
        customer_name="张三",
    )
    draft = build_reply_draft(fields, decision_path="auto_execute", risk_level="低")
    assert draft.enabled is True
    assert draft.mode == "rag_reply"
    assert draft.requires_human_review is False
    assert draft.sources
    assert "张三" in draft.body


def test_low_risk_without_sources_falls_back_to_human_draft():
    fields = ExtractedFields(
        issue_type="unknown_issue",
        severity="low",
        product_area="未知",
        issue_summary="一个很奇怪的问题",
        account_id="ACC-2",
    )
    draft = build_reply_draft(fields, decision_path="auto_execute", risk_level="低")
    assert draft.enabled is True
    assert draft.mode == "draft_for_human"
    assert draft.requires_human_review is True


def test_non_auto_path_has_no_reply():
    fields = ExtractedFields(
        issue_type="dashboard_issue",
        severity="low",
        issue_summary="仪表盘数据延迟",
    )
    draft = build_reply_draft(fields, decision_path="approval", risk_level="低")
    assert draft.enabled is False
    assert draft.mode == "none"


def test_sensitive_reply_language_downgrades_to_human_review():
    fields = ExtractedFields(
        issue_type="refund_request",
        severity="low",
        product_area="计费结算",
        issue_summary="退款处理",
        account_id="ACC-3",
        customer_name="李四",
    )
    draft = build_reply_draft(fields, decision_path="auto_execute", risk_level="低")
    assert draft.enabled is True
    assert draft.mode == "draft_for_human"
    assert draft.requires_human_review is True
    assert "安全规则" in draft.rationale


def test_reply_guard_uses_policy_rules():
    result = review_reply_text("我们承诺立即为您退款处理。")
    assert result.safe_to_send is False
    assert any("refund_commitment" in reason for reason in result.reasons)
