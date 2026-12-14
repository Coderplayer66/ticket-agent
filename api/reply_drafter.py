"""
Reply drafting service.

Builds a safe customer-facing reply for low-risk cases using lightweight RAG
from the local KB plus deterministic templates. When evidence is weak, the
service can still return a human-review draft instead of allowing auto-send.
"""

from __future__ import annotations

from typing import List
from textwrap import dedent

from openai import OpenAI

from core.extraction.config import LLMConfig
from core.privacy.pii_redactor import redact_pii
from core.state.case_state import ExtractedFields, ReplyDraft

from kb_index import retrieve_chunks
from kb_retriever import KEYWORD_RULES
from reply_guard import review_reply_text


def build_reply_draft(
    fields: ExtractedFields,
    decision_path: str,
    risk_level: str,
) -> ReplyDraft:
    if decision_path != "auto_execute" or risk_level != "低":
        return ReplyDraft()

    sources = _match_reply_sources(fields)
    if not sources:
        return ReplyDraft(
            enabled=True,
            mode="draft_for_human",
            subject=_subject_for(fields),
            body=_generic_reply(fields),
            confidence=0.42,
            requires_human_review=True,
            sources=[],
            rationale="低风险但缺少足够知识依据，生成草稿供人工确认。",
        )

    chunk_results = retrieve_chunks(" ".join(t for t in [fields.issue_type, fields.product_area, fields.issue_summary] if t), limit=3)
    llm_reply = _maybe_generate_llm_reply(fields, chunk_results)
    if llm_reply is not None:
        return llm_reply

    confidence = 0.76 if fields.account_id else 0.64
    requires_human_review = confidence < 0.7
    mode = "rag_reply" if confidence >= 0.7 else "draft_for_human"
    body = _render_reply(fields, sources)
    safety = review_reply_text(body)
    if not safety.safe_to_send:
        requires_human_review = True
        mode = "draft_for_human"

    return ReplyDraft(
        enabled=True,
        mode=mode,
        subject=_subject_for(fields),
        body=body,
        confidence=confidence,
        requires_human_review=requires_human_review,
        sources=sources,
        rationale=(
            "基于本地知识库和问题类型生成客户回复。"
            if not requires_human_review
            else (
                "已生成回复草稿，但建议人工确认后发送。"
                if safety.safe_to_send
                else "已生成回复草稿，但命中回复安全规则，需人工确认后发送。"
            )
        ),
    )


def _subject_for(fields: ExtractedFields) -> str:
    issue = fields.issue_type.replace("_", " ")
    return f"Re: 关于您的{issue}问题"


def _generic_reply(fields: ExtractedFields) -> str:
    customer = fields.customer_name or "您好"
    return (
        f"{customer}，\n\n"
        "我们已经收到您的来信，并已创建支持工单开始跟进。"
        "如果方便，请继续补充相关截图、时间点或复现步骤，我们会尽快处理并同步进展。\n\n"
        "支持团队"
    )


def _render_reply(fields: ExtractedFields, sources: List[str]) -> str:
    customer = fields.customer_name or "您好"
    summary = fields.issue_summary or "您反馈的问题"
    first_source = sources[0]
    return (
        f"{customer}，\n\n"
        f"我们已经收到并分析了您关于“{summary}”的反馈，目前系统已为您创建处理单并通知相关团队继续跟进。"
        "根据现有规则和知识库，我们会优先按标准流程排查并在后续同步处理进展。\n\n"
        f"参考依据：{first_source}\n\n"
        "如果您还有补充信息，也欢迎直接回复这封邮件。\n\n"
        "支持团队"
    )


def _match_reply_sources(fields: ExtractedFields) -> List[str]:
    tokens = [fields.issue_type, fields.product_area, fields.issue_summary]
    matched: List[str] = []

    keyword_aliases = {
        "login_failure": ["登录"],
        "report_export_failure": ["导出", "报表"],
        "refund_request": ["退款"],
        "api_timeout": ["api", "timeout", "502", "504"],
        "network_error": ["网络"],
        "dashboard_issue": ["dashboard", "仪表盘"],
    }

    for issue_kw in keyword_aliases.get(fields.issue_type, []):
        if issue_kw in KEYWORD_RULES:
            matched.append(KEYWORD_RULES[issue_kw])

    query = " ".join(t for t in tokens if t)
    for item in retrieve_chunks(query, limit=3):
        matched.append(
            f"kb_ref: {item['file_name']} (score={item['score']}; terms={', '.join(item['matched_terms'])})"
        )

    # stable unique
    unique: List[str] = []
    seen = set()
    for item in matched:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique[:3]


def _maybe_generate_llm_reply(fields: ExtractedFields, chunk_results: List[dict]) -> ReplyDraft | None:
    cfg = LLMConfig()
    if not cfg.enabled or not cfg.api_key or not chunk_results:
        return None

    client = OpenAI(
        api_key=cfg.api_key,
        base_url=cfg.base_url,
        max_retries=cfg.max_retries,
    )
    context = "\n\n".join(
        f"[{item['file_name']} score={item['score']}]\n{item['content']}"
        for item in chunk_results
    )
    prompt = dedent(
        f"""
        You are drafting a customer support email for an e-commerce after-sales team.
        Use the retrieved knowledge base context below to write a concise, professional email reply.
        Do not overpromise. If refund, compensation, legal, or account-change wording would be risky,
        keep the response conservative.

        Customer name: {fields.customer_name or "您好"}
        Issue type: {fields.issue_type}
        Product area: {fields.product_area}
        Issue summary: {redact_pii(fields.issue_summary or "", redact_emails=True).text}
        Evidence summary: {redact_pii(fields.evidence_summary or "", redact_emails=True).text}

        Retrieved RAG context:
        {context}

        Return strict JSON with keys: subject, body, confidence.
        """
    ).strip()

    try:
        resp = client.chat.completions.create(
            model=cfg.model,
            messages=[
                {"role": "system", "content": "You generate safe customer support replies as JSON."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=900,
            timeout=cfg.reply_timeout,
            response_format={"type": "json_object"},
        )
        import json

        raw = resp.choices[0].message.content if resp.choices else "{}"
        payload = json.loads(raw or "{}")
        body = str(payload.get("body", "")).strip()
        if not body:
            return None
        confidence = max(0.0, min(1.0, float(payload.get("confidence", 0.78))))
        safety = review_reply_text(body)
        return ReplyDraft(
            enabled=True,
            mode="llm_reply" if safety.safe_to_send and confidence >= 0.7 else "draft_for_human",
            subject=str(payload.get("subject", _subject_for(fields))).strip() or _subject_for(fields),
            body=body,
            confidence=confidence,
            requires_human_review=(not safety.safe_to_send) or confidence < 0.7,
            sources=[f"kb_ref: {item['file_name']} (score={item['score']})" for item in chunk_results],
            rationale="基于 Bitext/KB 检索结果由 LLM 自动生成客户回复草稿。",
            reasoning_summary=f"Used {len(chunk_results)} retrieved knowledge chunks to ground the reply draft.",
            thinking_trace=[
                "Retrieved the most relevant after-sales KB chunks for this complaint.",
                "Drafted a customer reply grounded in those KB snippets.",
                "Applied reply safety review before deciding whether human review is needed.",
            ],
        )
    except Exception:
        return None
