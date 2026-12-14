"""
Tests for core.extraction.llm_extractor.LLMExtractor.

All Anthropic Claude calls are mocked — no real network requests.
"""
import sys
from pathlib import Path

# Make project root importable when running pytest from tests/ or repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from unittest.mock import MagicMock

from core.extraction.llm_extractor import LLMExtractor


def _mock_claude_response(content: str, input_tokens: int = 10, output_tokens: int = 20):
    """Build a mocked return value for ``client.messages.create``."""
    resp = MagicMock()
    resp.content = [MagicMock()]
    resp.content[0].text = content
    resp.usage = MagicMock()
    resp.usage.input_tokens = input_tokens
    resp.usage.output_tokens = output_tokens
    return resp


@pytest.fixture
def extractor():
    return LLMExtractor(
        api_key="sk-ant-fake",
        model="claude-sonnet-4-20250514",
        prompt_version="v1",
        max_retries=2,
        timeout=10.0,
        enabled=True,
        mode="merge",
    )


class TestLLMExtractor:
    # ---------- happy path ----------

    def test_happy_path_login_issue(self, extractor):
        """Normal flow: Claude returns valid JSON → extracted dict is populated."""
        valid_json = """{
            "issue_type": "login_issue",
            "issue_type_confidence": 0.85,
            "issue_type_evidence": "matched keyword 'login'",
            "severity": "high",
            "severity_confidence": 0.8,
            "severity_evidence": "urgent tone",
            "product_area": "auth",
            "product_area_confidence": 0.9,
            "product_area_evidence": "login related",
            "identity_clues": [],
            "identity_clues_confidence": 0.0,
            "identity_clues_evidence": null,
            "missing_fields": [],
            "missing_fields_confidence": 0.0,
            "missing_fields_evidence": null,
            "issue_summary": "User cannot login",
            "issue_summary_confidence": 0.9,
            "issue_summary_evidence": null,
            "evidence_summary": null,
            "evidence_summary_confidence": 0.0,
            "evidence_summary_evidence": null
        }"""
        extractor._client = MagicMock()
        extractor._client.messages.create.return_value = _mock_claude_response(valid_json)

        extracted, call_record = extractor.extract(
            email_text="I cannot login to my account. Please help!",
            subject="Login issue",
        )

        assert extracted is not None
        # extracted is now an envelope dict
        assert extracted["issue_type"]["value"] == "login_issue"
        assert extracted["issue_type"]["confidence"] > 0.7
        assert extracted["issue_type"]["source"] == "llm"
        assert call_record["status"] == "success"
        assert call_record["model"] == "claude-sonnet-4-20250514"
        assert call_record["tokens_in"] == 10
        assert call_record["tokens_out"] == 20

    # ---------- failure path ----------

    def test_llm_timeout_failure(self, extractor):
        """Claude raises TimeoutError → extracted is None, status is failed."""
        extractor._client = MagicMock()
        extractor._client.messages.create.side_effect = TimeoutError(
            "Connection timed out"
        )

        extracted, call_record = extractor.extract(
            email_text="Something is wrong",
            subject="Bug report",
        )

        assert extracted is None
        assert call_record["status"] == "failed"
        assert "TimeoutError" in call_record["error"]

    # ---------- invalid JSON + retries ----------

    def test_invalid_json_retries_then_fail(self, extractor):
        """Claude returns garbage → retries max_retries times, then returns None."""
        extractor._client = MagicMock()
        extractor._client.messages.create.return_value = _mock_claude_response(
            "这不是JSON"
        )

        extracted, call_record = extractor.extract(
            email_text="Some email",
            subject="Test",
        )

        assert extracted is None
        assert call_record["status"] == "failed"
        # max_retries=2  →  3 attempts total (initial + 2 retries)
        assert extractor._client.messages.create.call_count == 3
        assert "exhausted 2 retries" in call_record["error"]
