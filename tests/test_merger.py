"""
Tests for core.extraction.merger.ExtractionMerger.

Validates every merge strategy defined in MERGE_POLICIES.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from core.extraction.merger import ExtractionMerger


@pytest.fixture
def merger():
    return ExtractionMerger()


class TestExtractionMerger:
    # ---------- llm_preferred (high confidence) ----------

    def test_issue_type_llm_high_confidence(self, merger):
        """LLM confidence 0.9 >= min 0.7 → adopt LLM issue_type."""
        rule_result = {
            "issue_type": {
                "value": "bug_report",
                "source": "rule",
                "confidence": None,
                "evidence": "keyword 'error'",
                "updated_by": "rule_engine:v1",
            },
        }
        llm_result = {
            "issue_type": {
                "value": "login_issue",
                "source": "llm",
                "confidence": 0.9,
                "evidence": "matched 'login'",
                "updated_by": "merger:v1",
            },
        }

        merged = merger.merge(rule_result, llm_result)
        assert merged["issue_type"]["value"] == "login_issue"
        assert merged["issue_type"]["source"] == "llm"

    # ---------- llm_preferred (low confidence) ----------

    def test_issue_type_llm_low_confidence_fallback(self, merger):
        """LLM confidence 0.5 < min 0.7 → keep rule issue_type."""
        rule_result = {
            "issue_type": {
                "value": "bug_report",
                "source": "rule",
                "confidence": None,
                "evidence": "keyword 'error'",
                "updated_by": "rule_engine:v1",
            },
        }
        llm_result = {
            "issue_type": {
                "value": "login_issue",
                "source": "llm",
                "confidence": 0.5,
                "evidence": "matched 'login'",
                "updated_by": "merger:v1",
            },
        }

        merged = merger.merge(rule_result, llm_result)
        assert merged["issue_type"]["value"] == "bug_report"
        assert merged["issue_type"]["source"] == "rule"

    # ---------- llm_preferred (severity, high confidence) ----------

    def test_severity_llm_high_confidence_overrides(self, merger):
        """rule=low, LLM=high with confidence 0.85 >= 0.7 → adopt LLM."""
        rule_result = {
            "severity": {
                "value": "low",
                "source": "rule",
                "confidence": None,
                "evidence": "default",
                "updated_by": "rule_engine:v1",
            },
        }
        llm_result = {
            "severity": {
                "value": "high",
                "source": "llm",
                "confidence": 0.85,
                "evidence": "urgent tone",
                "updated_by": "merger:v1",
            },
        }

        merged = merger.merge(rule_result, llm_result)
        assert merged["severity"]["value"] == "high"
        assert merged["severity"]["source"] == "llm"

    # ---------- union (missing_fields) ----------

    def test_missing_fields_union(self, merger):
        """rule=['account_id'], LLM=['account_id','phone'] → union both."""
        rule_result = {
            "missing_fields": {
                "value": ["account_id"],
                "source": "rule",
                "confidence": None,
                "evidence": "no account_id found",
                "updated_by": "rule_engine:v1",
            },
        }
        llm_result = {
            "missing_fields": {
                "value": ["account_id", "phone"],
                "source": "llm",
                "confidence": 0.8,
                "evidence": "missing phone too",
                "updated_by": "merger:v1",
            },
        }

        merged = merger.merge(rule_result, llm_result)
        assert "account_id" in merged["missing_fields"]["value"]
        assert "phone" in merged["missing_fields"]["value"]
        assert merged["missing_fields"]["source"] == "merged"

    # ---------- llm_result is None ----------

    def test_llm_none_returns_rule_copy(self, merger):
        """When LLM fails entirely, all fields fall back to rule."""
        rule_result = {
            "issue_type": {
                "value": "bug_report",
                "source": "rule",
                "confidence": None,
                "evidence": "keyword",
                "updated_by": "rule_engine:v1",
            },
            "severity": {
                "value": "low",
                "source": "rule",
                "confidence": None,
                "evidence": "default",
                "updated_by": "rule_engine:v1",
            },
            "missing_fields": {
                "value": ["account_id"],
                "source": "rule",
                "confidence": None,
                "evidence": "",
                "updated_by": "rule_engine:v1",
            },
        }

        merged = merger.merge(rule_result, None)
        assert merged["issue_type"]["value"] == "bug_report"
        assert merged["severity"]["value"] == "low"
        assert merged["missing_fields"]["value"] == ["account_id"]
        # ensure it is a copy, not the same object
        assert merged["missing_fields"]["value"] is not rule_result["missing_fields"]["value"]
