"""
LLM Path Reasoner — asks the LLM to reason holistically about which routing
path a ticket should take, independent of the rule engine's decision.

Unlike llm_advice.py (which only compares field *values* between rule and LLM
extractors), this module gives the LLM the full email context and extracted
fields and asks it to recommend a path with explicit reasoning.

The rule engine still *owns* the final path. LLM can:
  - Push auto_execute → approval when it spots risk rules can't see.
  - Push block → approval when it believes the ticket is recoverable.
  - Its reasoning is always stored on Decision.llm_path_reasoning for audit.

Fires only when LLM_ENABLED=true. Silent fallback on timeout / error.
"""
import json
import time
from typing import Any, Dict, Optional

from openai import OpenAI

from core.extraction.config import LLMConfig

_client: Optional[OpenAI] = None
_cfg: Optional[LLMConfig] = None


def _get_client() -> Optional[OpenAI]:
    global _client, _cfg
    cfg = LLMConfig()
    if not cfg.enabled or not cfg.api_key:
        return None
    if _client is None:
        _cfg = cfg
        _client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url)
    return _client


def _get_model() -> str:
    cfg = LLMConfig()
    return cfg.model or "deepseek-chat"


_SYSTEM_PROMPT = """你是一名资深 B2B SaaS 技术支持主管，负责决定工单的处理路径。

路径定义：
- auto_execute：信息完整、风险可控，系统可自动创建工单并通知相关团队，无需人工介入
- approval：需要人工审核后再执行，原因可能是高风险操作、身份信息不全或意图模糊
- block：信息严重不足或意图完全不可识别，无法进入任何处理流程

你的决策必须基于邮件内容和提取的字段，不能猜测未提及的信息。

请以 JSON 格式输出，包含以下字段：
{
  "recommended_path": "auto_execute" | "approval" | "block",
  "confidence": "high" | "medium" | "low",
  "reasoning": "简洁的中文推理（100字以内）",
  "key_factors": ["因素1", "因素2", ...]
}"""


_USER_TEMPLATE = """## 客户邮件

{email_text}

## 规则引擎提取的字段

- issue_type: {issue_type}
- severity: {severity}
- account_id: {account_id}
- customer_name: {customer_name}
- missing_fields: {missing_fields}
- risk_level: {risk_level}

## 规则引擎当前路径决策

path = {rule_path}
reason = {rule_reason}

## 你的任务

独立评估上述工单，给出你推荐的路径和理由。如果你认为规则引擎的决策正确，可以给出相同路径。
"""


def reason_about_path(
    email_text: str,
    fields: Any,
    rule_path: str,
    rule_reason: str,
    timeout_sec: float = 5.0,
) -> Optional[Dict[str, Any]]:
    """
    Returns a dict with keys: recommended_path, confidence, reasoning, key_factors.
    Returns None if LLM is disabled or the call fails.
    """
    client = _get_client()
    if client is None:
        return None

    # Build the user prompt from extracted fields
    f = fields if isinstance(fields, dict) else fields.model_dump()
    user_msg = _USER_TEMPLATE.format(
        email_text=email_text[:2000],  # truncate very long emails
        issue_type=f.get("issue_type", ""),
        severity=f.get("severity", ""),
        account_id=f.get("account_id", "") or "（未提取）",
        customer_name=f.get("customer_name", "") or "（未提取）",
        missing_fields=", ".join(f.get("missing_fields", [])) or "无",
        risk_level=f.get("risk_level", ""),
        rule_path=rule_path,
        rule_reason=rule_reason,
    )

    t0 = time.time()
    try:
        resp = client.chat.completions.create(
            model=_get_model(),
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            response_format={"type": "json_object"},
            temperature=0.0,
            timeout=timeout_sec,
        )
        raw = resp.choices[0].message.content or "{}"
        data = json.loads(raw)
        latency_ms = round((time.time() - t0) * 1000)

        # Validate required fields, fill defaults on partial response
        valid_paths = {"auto_execute", "approval", "block"}
        recommended = data.get("recommended_path", "")
        if recommended not in valid_paths:
            recommended = rule_path  # fallback to rule path if LLM returned garbage

        return {
            "recommended_path": recommended,
            "confidence": data.get("confidence", "low"),
            "reasoning": data.get("reasoning", ""),
            "key_factors": data.get("key_factors", []),
            "rule_path": rule_path,
            "agrees_with_rules": recommended == rule_path,
            "latency_ms": latency_ms,
            "model": _get_model(),
        }
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return None


def should_override_to_approval(reasoning: Optional[Dict[str, Any]], current_path: str) -> bool:
    """
    Returns True only when LLM recommends a more cautious path than rules:
      - LLM says "block" or "approval" but rules said "auto_execute"
      - Confidence is high or medium
    LLM cannot promote a path (e.g. cannot push block → auto_execute).
    """
    if not reasoning:
        return False
    if current_path != "auto_execute":
        return False
    recommended = reasoning.get("recommended_path", "")
    confidence = reasoning.get("confidence", "low")
    if recommended in ("approval", "block") and confidence in ("high", "medium"):
        return True
    return False
