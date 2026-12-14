"""
Rule-based field extractor.

Encapsulates the legacy keyword + regex extraction logic from `analyze` into a
single `RuleExtractor` class.  Every field is returned in a uniform envelope
with provenance metadata so the merge layer downstream can treat rule and LLM
outputs identically.
"""
import re
from typing import Any, Dict, List, Tuple


class RuleExtractor:
    VERSION = "rule_engine:v1"

    # ---------- public API ----------

    def extract(self, email_text: str, subject: str = "") -> Dict[str, Dict[str, Any]]:
        """
        Run rule-based extraction over an email.

        Returns a dict keyed by field name; each value is::

            {
                "value": <extracted value>,
                "source": "rule",
                "confidence": None,
                "evidence": <matched keyword / regex pattern / rule_id>,
                "updated_by": "rule_engine:v1",
            }
        """
        # Combine subject + body so keywords in the subject line are also caught.
        combined = f"{subject}\n{email_text}".lower()

        issue_type, issue_evidence = self._extract_issue_type(combined)
        severity, severity_evidence = self._extract_severity(combined)
        product_area, product_evidence = self._extract_product_area(issue_type)
        identity_clues, identity_evidence = self._extract_identity_clues(email_text)
        missing_fields, missing_evidence = self._extract_missing_fields(
            email_text, identity_clues
        )

        return {
            "issue_type": self._wrap(issue_type, issue_evidence),
            "severity": self._wrap(severity, severity_evidence),
            "product_area": self._wrap(product_area, product_evidence),
            "identity_clues": self._wrap(identity_clues, identity_evidence),
            "missing_fields": self._wrap(missing_fields, missing_evidence),
        }

    # ---------- internal helpers ----------

    def _wrap(self, value: Any, evidence: str) -> Dict[str, Any]:
        return {
            "value": value,
            "source": "rule",
            "confidence": None,
            "evidence": evidence,
            "updated_by": self.VERSION,
        }

    def _extract_issue_type(self, text: str) -> Tuple[str, str]:
        if any(kw in text for kw in ("login", "password", "sign in", "log in", "登入", "登录")):
            return "login_issue", "matched_keyword: login/password"

        if any(kw in text for kw in ("billing", "invoice", "charge", "扣费", "账单")):
            return "billing_issue", "matched_keyword: billing/invoice"

        if any(kw in text for kw in ("refund", "退费", "退款")):
            return "billing_issue", "matched_keyword: refund"

        if any(kw in text for kw in ("bug", "error", "crash", "broken", "fail", "报错", "错误")):
            return "bug_report", "matched_keyword: bug/error"

        if any(kw in text for kw in ("feature", "enhancement", "improvement", "建议", "需求")):
            return "feature_request", "matched_keyword: feature/enhancement"

        return "other", "no_keyword_matched"

    def _extract_severity(self, text: str) -> Tuple[str, str]:
        if any(kw in text for kw in ("urgent", "critical", "asap", "immediately", "紧急", "严重")):
            return "critical", "matched_keyword: urgent/critical"

        if any(kw in text for kw in ("2 days", "two days", "48 hours", "本周", "week")):
            return "high", "matched_keyword: time_bound/2days"

        if any(kw in text for kw in ("soon", "whenever", "方便时")):
            return "low", "matched_keyword: soon/whenever"

        return "medium", "default_severity"

    def _extract_product_area(self, issue_type: str) -> Tuple[str, str]:
        mapping = {
            "login_issue": "auth",
            "billing_issue": "billing",
            "bug_report": "other",
            "feature_request": "other",
            "account_access": "auth",
            "payment_failed": "billing",
            "other": "other",
        }
        area = mapping.get(issue_type, "other")
        return area, f"mapped_from_issue_type:{issue_type}"

    def _extract_identity_clues(self, text: str) -> Tuple[List[Dict[str, Any]], str]:
        clues: List[Dict[str, Any]] = []
        evidence_parts: List[str] = []

        # email
        for e in re.findall(r"[\w.-]+@[\w.-]+\.[a-zA-Z]{2,}", text):
            clues.append({"kind": "email", "value": e, "strength": "strong"})
            evidence_parts.append(f"regex_email:{e}")

        # account_id (ACC-XXXX)
        for a in re.findall(r"ACC-\d+", text):
            clues.append({"kind": "account_id", "value": a, "strength": "strong"})
            evidence_parts.append(f"regex_account_id:{a}")

        # phone (Chinese mobile)
        for p in re.findall(r"\b1[3-9]\d{9}\b", text):
            clues.append({"kind": "phone", "value": p, "strength": "strong"})
            evidence_parts.append(f"regex_phone:{p}")

        # order_id (ORD-XXXX)
        for o in re.findall(r"ORD-\d+", text):
            clues.append({"kind": "order_id", "value": o, "strength": "strong"})
            evidence_parts.append(f"regex_order_id:{o}")

        evidence = "; ".join(evidence_parts) if evidence_parts else "no_identity_found"
        return clues, evidence

    def _extract_missing_fields(
        self, text: str, identity_clues: List[Dict[str, Any]]
    ) -> Tuple[List[str], str]:
        missing: List[str] = []
        evidence_parts: List[str] = []

        has_account = any(c.get("kind") == "account_id" for c in identity_clues)
        if not has_account:
            missing.append("account_id")
            evidence_parts.append("missing: account_id")

        if len(text.strip()) < 50:
            missing.append("issue_detail")
            evidence_parts.append("missing: issue_detail (text too short)")

        evidence = "; ".join(evidence_parts) if evidence_parts else "no_missing_fields"
        return missing, evidence
