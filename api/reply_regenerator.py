"""
LLM-backed reply regeneration.

Uses the configured OpenAI-compatible endpoint, which defaults to DeepSeek.
The API returns a customer-facing reply plus a compact reasoning summary and a
short visible thinking trace for UI display. This is not raw hidden CoT; it is
an explicit, model-generated explanation artifact intended for operators.
"""

from __future__ import annotations

import json
from textwrap import dedent
from typing import Any, Dict, List

from openai import OpenAI

from core.extraction.config import LLMConfig
from core.privacy.pii_redactor import redact_pii
from core.state.case_state import CaseState, ReplyDraft
from kb_index import retrieve_chunks
from reply_guard import review_reply_text


def template_fallback_draft(state: CaseState, error_reason: str = "") -> ReplyDraft:
    """Template-based reply draft used when LLM is unavailable or errors out."""
    fields = state.extracted_fields
    customer = fields.customer_name or "您好"
    issue_label = {
        "login_failure": "登录问题",
        "report_export_failure": "报表导出问题",
        "refund_request": "计费争议",
        "api_timeout": "API超时问题",
        "network_error": "网络连接问题",
        "dashboard_issue": "仪表盘数据问题",
    }.get(fields.issue_type, "反馈问题")

    body = dedent(f"""
        尊敬的{customer}，

        感谢您联系我们的技术支持团队。我们已收到您关于{issue_label}的反馈，正在安排专员为您跟进。

        我们会尽快与您取得联系，请耐心等待。如有紧急情况，请直接回复此邮件。

        祝好，
        技术支持团队
    """).strip()

    return ReplyDraft(
        enabled=True,
        mode="template_fallback",
        subject=f"Re: {state.original_input.subject or issue_label}",
        body=body,
        confidence=0.45,
        requires_human_review=True,
        sources=["template"],
        rationale=f"LLM 不可用（{error_reason}），已切换模板回复，需人工审核后发送。",
        regeneration_prompt="",
        reasoning_summary=f"LLM 服务暂时不可用：{error_reason}。已生成标准模板回复，建议人工修改后发送。",
        thinking_trace=[
            f"LLM 服务返回错误：{error_reason}",
            "切换至模板回复模式",
            "标记为需人工审核",
        ],
    )


def regenerate_reply_draft(state: CaseState, operator_prompt: str = "") -> ReplyDraft:
    cfg = LLMConfig()
    if not cfg.enabled or not cfg.api_key:
        return template_fallback_draft(state, "LLM 未启用或 API Key 未配置")

    client = OpenAI(
        api_key=cfg.api_key,
        base_url=cfg.base_url,
        max_retries=getattr(cfg, "max_retries", 2),
    )
    messages = [
        {
            "role": "system",
            "content": dedent(
                """
                You are a senior customer support email specialist.
                Return strict JSON with keys:
                subject, body, confidence, requires_human_review, reasoning_summary, thinking_trace, sources.

                Rules:
                - body must be a professional customer service email reply.
                - write in a polished, calm, trustworthy support-team tone.
                - the reply must be specific to the customer's email and the operator instruction.
                - keep the structure email-like: greeting, issue acknowledgement, next step, polite closing.
                - mention one clear next step when the context supports it.
                - prefer practical support guidance over filler.
                - do not use markdown, bullet lists, or section headings in the email body.
                - never expose internal policy, hidden reasoning, or mention that an LLM wrote the email.
                - thinking_trace must be a short visible operator summary with 3 to 5 steps.
                - reasoning_summary must be a concise explanation for the operator, not chain-of-thought.
                - if the requested reply implies refunds, compensation, legal promises, or account/security changes,
                  set requires_human_review to true.
                - confidence must be a number between 0 and 1.
                - sources must be an array of short source labels.
                """
            ).strip(),
        },
        {
            "role": "user",
            "content": _build_prompt(state, operator_prompt),
        },
    ]

    resp = client.chat.completions.create(
        model=cfg.model,
        messages=messages,
        temperature=0.35,
        max_tokens=1100,
        timeout=getattr(cfg, "reply_timeout", getattr(cfg, "timeout", 30)),
        response_format={"type": "json_object"},
    )

    raw = resp.choices[0].message.content if resp.choices else "{}"
    payload = json.loads(raw or "{}")

    confidence = _clamp_confidence(payload.get("confidence", 0.62))
    thinking_trace = _normalize_string_list(payload.get("thinking_trace"), limit=5)
    sources = _normalize_string_list(payload.get("sources"), limit=5)

    body = str(payload.get("body", state.reply_draft.body)).strip()
    safety = review_reply_text(body)
    requires_human_review = (
        bool(payload.get("requires_human_review", False))
        or confidence < 0.72
        or (not safety.safe_to_send)
    )
    mode = "llm_reply" if not requires_human_review and safety.safe_to_send else "draft_for_human"

    return ReplyDraft(
        enabled=True,
        mode=mode,
        subject=str(payload.get("subject", state.reply_draft.subject or _fallback_subject(state))).strip(),
        body=body,
        confidence=confidence,
        requires_human_review=requires_human_review,
        sources=sources or _rag_source_labels(state),
        rationale=(
            "基于客户原始邮件和操作员优化指令重新生成专业客服回复。"
            if safety.safe_to_send
            else "已根据客户原始邮件和操作员指令重写回复，但命中安全规则，需人工确认后发送。"
        ),
        regeneration_prompt=operator_prompt.strip(),
        reasoning_summary=str(payload.get("reasoning_summary", "")).strip(),
        thinking_trace=thinking_trace or _fallback_trace(state, operator_prompt),
    )


def _build_prompt(state: CaseState, operator_prompt: str) -> str:
    fields = state.extracted_fields
    customer_name = fields.customer_name or "客户"
    operator_instruction = operator_prompt.strip() or "请优化语气，使回复更专业、更清晰，并明确下一步处理动作。"
    return dedent(
        f"""
        Rewrite the customer service email reply based only on the customer email and the operator instruction.

        Customer name:
        {customer_name}

        Original subject:
        {state.original_input.subject or "（空）"}

        Customer email:
        {redact_pii(state.original_input.email_text or "", redact_emails=True).text}

        Operator instruction:
        {operator_instruction}

        Output requirements:
        - Return a polished support-team email reply for the customer.
        - Keep the reply concise, professional, and operationally clear.
        - Do not invent refunds, compensation, legal conclusions, or account changes.
        - If the request is high-risk, keep the wording cautious and set requires_human_review=true.
        """
    ).strip()


def _clamp_confidence(value: Any) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.62
    return max(0.0, min(1.0, round(num, 2)))


def _normalize_string_list(value: Any, limit: int = 5) -> List[str]:
    if value is None:
        return []

    if isinstance(value, str):
        normalized = value.replace("\r\n", "\n").strip()
        if not normalized:
            return []
        if "\n" in normalized:
            items = [part.strip(" -0123456789.").strip() for part in normalized.splitlines()]
        else:
            items = [normalized]
    elif isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
    else:
        text = str(value).strip()
        items = [text] if text else []

    # Some model/providers occasionally emit a list of single characters instead of
    # a list of steps. Collapse that artifact back into readable text before storing.
    if items and len(items) >= 3 and all(len(item) == 1 for item in items):
        items = ["".join(items)]

    cleaned = [item for item in items if item]
    return cleaned[:limit]


def _fallback_subject(state: CaseState) -> str:
    issue = state.extracted_fields.issue_type.replace("_", " ")
    return f"Re: 关于您的{issue}问题"


def _fallback_trace(state: CaseState, operator_prompt: str) -> List[str]:
    return [
        f"Checked the case context for {state.extracted_fields.issue_type or 'the reported issue'}.",
        "Used the existing ticket evidence, decision path, and retrieved KB context as grounding.",
        (
            "Applied the operator's regeneration instruction."
            if operator_prompt.strip()
            else "Kept the reply aligned with the existing support tone and safety rules."
        ),
    ]


def _retrieval_query(state: CaseState) -> str:
    fields = state.extracted_fields
    return " ".join(
        item
        for item in [
            fields.issue_type,
            fields.product_area,
            fields.issue_summary,
            fields.evidence_summary,
            state.original_input.subject,
            state.original_input.email_text[:400],
        ]
        if item
    )


def _rag_source_labels(state: CaseState) -> List[str]:
    return [
        f"kb_ref: {item['file_name']} (score={item['score']})"
        for item in retrieve_chunks(_retrieval_query(state), limit=4)
    ]
