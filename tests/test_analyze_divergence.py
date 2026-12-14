"""
Integration test: LLM-rules divergence forces approval end-to-end through
analyze_case. We stub the ExtractionService output so the test is hermetic
(no real LLM call).
"""
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import case_service  # noqa: E402
from core.state.case_state import reset_store  # noqa: E402


def _fake_extract(email_text: str, subject: str = "", attachments=None):
    """
    Return a stubbed envelope where:
        - rule classifies issue_type=dashboard_issue (low severity)
          -> merged path would normally be auto_execute
        - LLM classifies issue_type=billing_issue (i.e. refund_request)
          -> decision-load-bearing disagreement with rule
        - both agree severity=low, so the overlay doesn't pre-escalate the path
    Expected: force_approval kicks in and downgrades auto_execute -> approval.
    """
    extracted = {
        "issue_type": {"value": "dashboard_issue", "source": "rule"},
        "severity": {"value": "low", "source": "merged"},
    }
    raw_rule = {
        "issue_type": {"value": "dashboard_issue", "source": "rule"},
        "severity": {"value": "low", "source": "rule"},
    }
    raw_llm = {
        "issue_type": {"value": "billing_issue", "source": "llm"},
        "severity": {"value": "low", "source": "llm"},
    }
    return extracted, raw_rule, raw_llm, []


def test_divergence_forces_approval_end_to_end():
    reset_store()
    email = "仪表盘图表加载有点慢，account_id: ACC-9999，我是 张三"
    with patch.object(case_service.extraction_service, "extract", side_effect=_fake_extract):
        state = case_service.analyze_case(email_text=email, subject="dashboard slow")

    advice = state.decision.llm_advice
    assert advice is not None, "llm_advice must be populated on every analyze"
    assert advice["agreement"] == "disagree"
    assert advice["forced_approval"] is True
    assert advice["original_path"] in ("auto_execute", "approval", "block")
    # Divergence on severity must pull path into approval
    assert state.decision.path == "approval"
    assert state.decision.approval_required is True
    # Audit trail must mention the forced downgrade
    assert any("llm_vs_rules" in r for r in state.decision.decision_rules)


def test_agreement_leaves_path_alone():
    reset_store()

    def _agree_extract(email_text, subject="", attachments=None):
        extracted = {
            "issue_type": {"value": "dashboard_issue", "source": "merged"},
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

    email = "仪表盘加载慢，account_id: ACC-1111，我是 李四"
    with patch.object(case_service.extraction_service, "extract", side_effect=_agree_extract):
        state = case_service.analyze_case(email_text=email, subject="dashboard")

    advice = state.decision.llm_advice
    assert advice["agreement"] == "agree"
    assert advice["forced_approval"] is False
