"""
LLM-based field extractor.

- Reads LLM_ENABLED / LLM_MODE / LLM_MODEL / OPENAI_API_KEY from .env.
- Calls OpenAI with a structured prompt to extract ticket fields from email text.
- Merges LLM output with rule-extracted fields according to LLM_MODE:
    * "merge"   : rule fields win, LLM fills only empty / default values
    * "replace" : LLM fields win unconditionally (opt-in, useful for eval)
- Tracks provenance: any field filled by LLM is tagged source="llm".
- On timeout or error, falls back silently to rule fields so the pipeline never breaks.

Audit stages emitted by caller (main.py):
    llm_extraction_started / llm_extraction_completed
"""
import json
import os
import sys
import time
from pathlib import Path

# Make `core.*` importable when this module is imported standalone.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from openai import OpenAI

from core.state.case_state import ExtractedFields, FieldSource

# Load env from project root (one level above api/)
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

LLM_ENABLED = os.getenv("LLM_ENABLED", "false").lower() == "true"
LLM_MODE = os.getenv("LLM_MODE", "merge")          # merge | replace
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

_client: Optional[OpenAI] = None


def _get_client() -> Optional[OpenAI]:
    global _client
    if not LLM_ENABLED or not OPENAI_API_KEY:
        return None
    if _client is None:
        _client = OpenAI(api_key=OPENAI_API_KEY)
    return _client


_EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "issue_type": {
            "type": "string",
            "description": (
                "工单类型，只能取以下之一：login_failure / report_export_failure / "
                "refund_request / api_timeout / network_error / dashboard_issue / unknown"
            ),
        },
        "severity": {
            "type": "string",
            "description": "严重程度：high / medium / low",
        },
        "product_area": {
            "type": "string",
            "description": "产品域，例如：API网关、仪表盘、计费结算、登录认证、未知",
        },
        "issue_summary": {
            "type": "string",
            "description": "一句话总结问题（80字以内）",
        },
        "account_id": {"type": "string", "description": "客户账户ID，例如 ACC-1234"},
        "email": {"type": "string", "description": "客户联系邮箱"},
        "domain": {"type": "string", "description": "邮箱域名"},
        "company_name": {"type": "string", "description": "公司名称"},
        "plan": {"type": "string", "description": "套餐类型，例如 Enterprise / Professional / 旗舰版 / 企业版"},
        "customer_name": {"type": "string", "description": "客户联系人姓名"},
    },
    "required": [
        "issue_type", "severity", "product_area", "issue_summary",
        "account_id", "email", "domain", "company_name", "plan", "customer_name",
    ],
    "additionalProperties": False,
}

_PROMPT_TEMPLATE = """你是一名 B2B SaaS 技术支持工单的智能提取助手。
请仔细阅读下面的客户邮件正文，提取关键字段并以 JSON 返回。

可接受的 issue_type 取值：
- login_failure（登录失败）
- report_export_failure（报表导出失败）
- refund_request（退款/扣费）
- api_timeout（API 超时/网关错误）
- network_error（网络错误）
- dashboard_issue（仪表盘/数据看板问题）
- unknown（无法识别）

severity 取值：high / medium / low

如果某个字段在邮件中确实没有提到，请返回空字符串 ""，不要猜测。

邮件正文：
---
{text}
---
"""


def _extract_with_llm(text: str, timeout_sec: float = 5.0) -> Optional[Dict[str, Any]]:
    client = _get_client()
    if client is None:
        return None

    try:
        resp = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are a structured-data extraction assistant. Output ONLY valid JSON matching the requested schema.",
                },
                {
                    "role": "user",
                    "content": _PROMPT_TEMPLATE.format(text=text),
                },
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
            timeout=timeout_sec,
        )
        raw = resp.choices[0].message.content or "{}"
        data = json.loads(raw)
        # Basic validation: required keys must exist
        for key in _EXTRACTION_SCHEMA["required"]:
            if key not in data:
                data[key] = ""
        return data
    except Exception:
        # Any failure (timeout, parse error, API error) → silent fallback
        return None


def _is_empty_or_default(field_name: str, value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        v = value.strip()
        if v == "":
            return True
        if field_name == "issue_type" and v.lower() == "unknown":
            return True
        if field_name == "severity" and v.lower() == "low":
            return False  # low is a valid explicit value
        if field_name == "product_area" and v == "未知":
            return True
        return False
    return True


def merge_with_rule_fields(rule_fields: ExtractedFields, text: str) -> ExtractedFields:
    """
    Given rule-extracted fields, optionally enrich them with LLM output.

    Returns a *new* ExtractedFields instance and a dict of provenance updates
    (field_name -> "llm") for any field that the LLM filled.

    If LLM is disabled or fails, returns (rule_fields copy, empty provenance).
    """
    llm_data = _extract_with_llm(text)
    if llm_data is None:
        # Return a shallow clone so caller can mutate without side effects
        cloned = rule_fields.model_copy(deep=True)
        return cloned, {}

    # Build new field values based on LLM_MODE
    updates: Dict[str, Any] = {}
    llm_sources: Dict[str, FieldSource] = {}

    # Fields that the LLM can contribute to
    llm_field_names = [
        "issue_type", "severity", "product_area", "issue_summary",
        "account_id", "email", "domain", "company_name", "plan", "customer_name",
    ]

    for name in llm_field_names:
        llm_value = llm_data.get(name, "")
        rule_value = getattr(rule_fields, name)

        if LLM_MODE == "replace":
            if not _is_empty_or_default(name, llm_value):
                updates[name] = llm_value
                llm_sources[name] = "llm"
            else:
                updates[name] = rule_value
        else:  # merge (default)
            # If rule already produced a non-empty value, keep it
            if not _is_empty_or_default(name, rule_value):
                updates[name] = rule_value
            elif not _is_empty_or_default(name, llm_value):
                updates[name] = llm_value
                llm_sources[name] = "llm"
            else:
                updates[name] = rule_value

    # Derive domain from email if LLM filled email but left domain empty
    if updates.get("email") and not updates.get("domain"):
        updates["domain"] = updates["email"].split("@")[1]
        if "domain" not in llm_sources and llm_sources.get("email") == "llm":
            llm_sources["domain"] = "llm"

    new_fields = ExtractedFields(
        issue_type=updates.get("issue_type", rule_fields.issue_type),
        severity=updates.get("severity", rule_fields.severity),
        product_area=updates.get("product_area", rule_fields.product_area),
        issue_summary=updates.get("issue_summary", rule_fields.issue_summary),
        evidence_summary=rule_fields.evidence_summary,
        account_id=updates.get("account_id", rule_fields.account_id),
        email=updates.get("email", rule_fields.email),
        domain=updates.get("domain", rule_fields.domain),
        company_name=updates.get("company_name", rule_fields.company_name),
        plan=updates.get("plan", rule_fields.plan),
        customer_name=updates.get("customer_name", rule_fields.customer_name),
        missing_fields=list(rule_fields.missing_fields),
        classification_rules=list(rule_fields.classification_rules),
        field_sources=dict(rule_fields.field_sources),
    )

    # Merge provenance: existing sources win unless this field was just filled by LLM
    for k, v in llm_sources.items():
        if k not in new_fields.field_sources or new_fields.field_sources.get(k) == "unset":
            new_fields.field_sources[k] = v
        # If rule already tagged it, keep rule/human_override unless LLM_MODE=replace
        elif LLM_MODE == "replace":
            new_fields.field_sources[k] = v

    return new_fields, llm_sources


def llm_enabled() -> bool:
    return LLM_ENABLED
