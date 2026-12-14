"""Unit tests for PII redaction and LLM prompt sanitization."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.extraction.llm_extractor import LLMExtractor
from core.privacy.pii_redactor import redact_pii


class TestPIIRedactor(unittest.TestCase):
    def test_redacts_card_phone_id_secret_and_email(self) -> None:
        sample = (
            "Contact alice@example.com or +852 9123 4567 / 13812345678. "
            "Card 4111-1111-1111-1111, SSN 123-45-6789, key sk-testsecret1234567890."
        )
        res = redact_pii(sample, redact_emails=True)
        self.assertTrue(res.redacted_any)
        self.assertNotIn("alice@example.com", res.text)
        self.assertNotIn("9123 4567", res.text)
        self.assertNotIn("13812345678", res.text)
        self.assertNotIn("4111-1111-1111-1111", res.text)
        self.assertNotIn("123-45-6789", res.text)
        self.assertNotIn("sk-testsecret1234567890", res.text)
        self.assertEqual(res.counts.get("phone"), 2)
        self.assertEqual(res.counts.get("card"), 1)
        self.assertEqual(res.counts.get("secret"), 1)
        self.assertEqual(res.counts.get("email"), 1)

    def test_preserves_order_ids_and_normal_text(self) -> None:
        sample = "Order ORD-2026-88412 failed with HTTP 502 on dashboard."
        res = redact_pii(sample, redact_emails=True)
        self.assertFalse(res.redacted_any)
        self.assertEqual(res.text, sample)

    def test_llm_extractor_redacts_pii_before_api_call(self) -> None:
        extractor = LLMExtractor(
            api_key="sk-fake",
            model="deepseek-chat",
            prompt_version="v1",
            max_retries=0,
            enabled=True,
            mode="merge",
        )
        mock_resp = MagicMock()
        mock_resp.choices = [MagicMock()]
        mock_resp.choices[0].message.content = (
            '{"issue_type":"login_issue","issue_type_confidence":0.9,'
            '"severity":"high","severity_confidence":0.8,'
            '"product_area":"auth","product_area_confidence":0.9,'
            '"identity_clues":[],"missing_fields":[],'
            '"issue_summary":"Cannot sign in","issue_summary_confidence":0.85}'
        )
        mock_resp.usage = MagicMock(prompt_tokens=10, completion_tokens=15)
        extractor._client = MagicMock()
        extractor._client.chat.completions.create.return_value = mock_resp

        _, record = extractor.extract(
            email_text="My phone is 13812345678 and card 4111-1111-1111-1111, cannot login.",
            subject="Login error",
        )
        sent_messages = extractor._client.chat.completions.create.call_args.kwargs["messages"]
        combined = " ".join(m["content"] for m in sent_messages)
        self.assertNotIn("13812345678", combined)
        self.assertNotIn("4111-1111-1111-1111", combined)
        self.assertIn("[REDACTED_PHONE]", combined)
        self.assertIn("[REDACTED_CARD]", combined)
        self.assertGreaterEqual(record.get("pii_redacted", {}).get("phone", 0), 1)


if __name__ == "__main__":
    unittest.main()
