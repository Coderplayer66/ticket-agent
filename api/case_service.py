"""
CaseService — synchronous business logic for analyze + execute.

Extracted from api/main.py so that both the HTTP endpoints and the
email ingestion pipeline can share the same code path.
"""
import os
from typing import Any, Dict, List, Optional

from core.adapters.base import AdapterRequest
from core.adapters.registry import create_default_registry
from core.extraction.config import LLMConfig
from core.extraction.llm_extractor import LLMExtractor
from core.extraction.merger import ExtractionMerger
from core.extraction.pdf_extractor import extract_text_from_pdf_bytes
from core.extraction.rule_extractor import RuleExtractor
from core.extraction.service import ExtractionService
from core.state.case_state import (
    AdapterCall,
    ApprovalState,
    Attachment,
    CaseState,
    Decision,
    ExecutionState,
    ExtractedFields,
    OriginalInput,
    save_case,
)

from audit_log import generate_run_id, log_event
from decision import (
    classify_issue_type,
    classify_severity,
    compute_missing_fields,
    decide,
    extract_identity,
    infer_rule_sources,
    product_area_for,
)
from kb_retriever import retrieve_rules
from llm_advice import compute_llm_advice, should_force_approval
from llm_path_reasoner import reason_about_path, should_override_to_approval
from action_planner import build_action_plan, render_recommended_action
from blocker_builder import build_blockers
from sla import apply_sla
from system_profile import build_system_profile, execution_policy_snapshot
from reply_drafter import build_reply_draft


# ---------------------------------------------------------------------------
# shared extraction service
# ---------------------------------------------------------------------------
_llm_cfg = LLMConfig()
_rule_extractor = RuleExtractor()
_llm_extractor = LLMExtractor(
    api_key=_llm_cfg.api_key,
    model=_llm_cfg.model,
    prompt_version=_llm_cfg.prompt_version,
    max_retries=_llm_cfg.max_retries,
    timeout=_llm_cfg.timeout,
    enabled=_llm_cfg.enabled,
    mode=_llm_cfg.mode,
    base_url=_llm_cfg.base_url,
)
_merger = ExtractionMerger()
extraction_service = ExtractionService(_rule_extractor, _llm_extractor, _merger)


# ---------------------------------------------------------------------------
# helpers (mirrored from api/main.py)
# ---------------------------------------------------------------------------

from field_builder import build_extracted_fields as _build_extracted_fields  # noqa: E402


def _flatten_compat(state: CaseState) -> dict:
    """Build a response dict that carries full CaseState + flat top-level mirrors."""
    f = state.extracted_fields
    d = state.decision
    payload = state.model_dump()
    payload.update({
        "issue_type": f.issue_type,
        "severity": f.severity,
        "product_area": f.product_area,
        "issue_summary": f.issue_summary,
        "evidence_summary": f.evidence_summary,
        "account_id": f.account_id,
        "customer_name": f.customer_name,
        "missing_fields": list(f.missing_fields),
        "has_unreadable_attachment": f.has_unreadable_attachment,
        "attachment_metadata": f.attachment_metadata,
        "path": d.path,
        "reason": d.reason,
        "recommended_action": d.recommended_action,
        "risk_level": d.risk_level,
        "approval_required": d.approval_required,
        "should_auto_execute": d.should_auto_execute,
        "matched_rules": list(d.matched_rules),
        "llm_advice": d.llm_advice,
        "llm_path_reasoning": d.llm_path_reasoning,
        "action_plan": d.action_plan.model_dump() if d.action_plan else None,
        "blockers": [b.model_dump() for b in d.blockers],
        "reply_draft": state.reply_draft.model_dump(),
        "approval_deadline": state.approval_state.deadline_at,
        "approval_sla_minutes": state.approval_state.sla_minutes,
    })
    return payload


# ---------------------------------------------------------------------------
# analyze
# ---------------------------------------------------------------------------

def analyze_case(
    email_text: str,
    subject: str = "",
    attachments: Optional[List[Attachment]] = None,
) -> CaseState:
    """
    Synchronous analyze. Shared by /analyze endpoint and email ingestion pipeline.

    Returns the saved CaseState (not the flattened compat payload — the caller
    can call `_flatten_compat` if it needs HTTP-response shape).
    """
    run_id = generate_run_id()
    text = email_text
    attachments = attachments or []

    log_event(
        run_id,
        "case_created",
        "success",
        "收到邮件分析请求",
        data={
            "email_text": text,
            "attachment_count": len(attachments),
            "attachment_names": [a.filename for a in attachments],
            "system_profile": execution_policy_snapshot(),
        },
    )

    extracted, raw_rule, raw_llm, new_events = extraction_service.extract(
        email_text=text,
        subject=subject,
        attachments=attachments,
    )

    for ev in new_events:
        log_event(
            run_id,
            ev["event_type"],
            "success",
            f"{ev['actor']}: {ev['event_type']}",
            data=ev["payload"],
        )

    fields = _build_extracted_fields(extracted, text, attachments)
    fields.missing_fields = compute_missing_fields(fields, text)

    log_event(
        run_id,
        "extraction_completed",
        "success" if fields.issue_type != "unknown" else "blocked",
        f"issue_type={fields.issue_type}, severity={fields.severity}, account_id={fields.account_id or '无'}",
        data={"extracted_fields": fields.model_dump()},
    )

    decision = decide(fields, text)

    # ---- LLM-as-advisor: compare LLM extraction against rule extraction ----
    # Rules own the decision; LLM only advises. If the two disagree on a
    # decision-load-bearing field (issue_type / severity) AND rules would
    # auto-execute, downgrade to approval so a human breaks the tie.
    advice = compute_llm_advice(raw_rule, raw_llm)
    decision.llm_advice = advice
    log_event(
        run_id,
        "llm_advice_computed",
        "success",
        f"agreement={advice['agreement']}, divergences={len(advice['divergences'])}",
        data={"llm_advice": advice},
    )
    if should_force_approval(advice, decision.path):
        original_path = decision.path
        decision.path = "approval"
        decision.approval_required = True
        decision.should_auto_execute = False
        divergence_summary = ", ".join(
            f"{d['field']}: rule={d['rule_value']} vs llm={d['llm_value']}"
            for d in advice["divergences"]
        )
        reason_tail = f"；LLM 与规则分歧强制转审批（{divergence_summary}）"
        decision.reason = (decision.reason or "") + reason_tail
        decision.decision_rules.append(f"llm_vs_rules: disagree -> force approval ({divergence_summary})")
        decision.matched_rules.append(f"llm_vs_rules: disagree -> force approval ({divergence_summary})")
        advice["forced_approval"] = True
        advice["original_path"] = original_path
        log_event(
            run_id,
            "llm_divergence_forced_approval",
            "requires_review",
            f"{original_path} -> approval ({divergence_summary})",
            data={"llm_advice": advice, "original_path": original_path},
        )
    else:
        advice["forced_approval"] = False

    # ---- LLM holistic path reasoning ----
    path_reasoning = reason_about_path(
        email_text=text,
        fields=fields,
        rule_path=decision.path,
        rule_reason=decision.reason,
    )
    decision.llm_path_reasoning = path_reasoning
    if path_reasoning is not None:
        log_event(
            run_id,
            "llm_path_reasoning_completed",
            "success" if path_reasoning.get("agrees_with_rules") else "requires_review",
            (
                f"llm_recommended={path_reasoning['recommended_path']}, "
                f"rule_path={path_reasoning['rule_path']}, "
                f"confidence={path_reasoning['confidence']}, "
                f"agrees={path_reasoning['agrees_with_rules']}"
            ),
            data={"llm_path_reasoning": path_reasoning},
        )
        if should_override_to_approval(path_reasoning, decision.path):
            original_path = decision.path
            decision.path = "approval"
            decision.approval_required = True
            decision.should_auto_execute = False
            decision.reason = (
                (decision.reason or "")
                + f"；LLM 路径推理建议 {path_reasoning['recommended_path']} "
                f"（置信度={path_reasoning['confidence']}）：{path_reasoning['reasoning']}"
            )
            decision.decision_rules.append(
                f"llm_path_reasoning: {original_path} -> approval "
                f"(confidence={path_reasoning['confidence']})"
            )
            decision.matched_rules.append(
                f"llm_path_reasoning: {original_path} -> approval "
                f"(confidence={path_reasoning['confidence']})"
            )
            path_reasoning["overrode_rule_path"] = True
            path_reasoning["original_rule_path"] = original_path
            log_event(
                run_id,
                "llm_path_reasoning_override",
                "requires_review",
                f"LLM 推理将路径从 {original_path} 降级为 approval",
                data={"llm_path_reasoning": path_reasoning, "original_path": original_path},
            )
        else:
            if path_reasoning is not None:
                path_reasoning["overrode_rule_path"] = False

    # ---- build structured ActionPlan + Blockers (agent-product layer) ----
    reply_draft = build_reply_draft(fields, decision.path, decision.risk_level)
    if reply_draft.enabled:
        log_event(
            run_id,
            "reply_draft_built",
            "success" if not reply_draft.requires_human_review else "requires_review",
            f"mode={reply_draft.mode}, confidence={reply_draft.confidence}",
            data={"reply_draft": reply_draft.model_dump()},
        )

    plan = build_action_plan(fields, case_id=run_id, llm_advice=advice, reply_draft=reply_draft)
    decision.action_plan = plan
    decision.recommended_action = render_recommended_action(plan) or decision.recommended_action
    decision.blockers = build_blockers(fields, decision)
    log_event(
        run_id,
        "plan_built",
        "success",
        (
            f"steps={len(plan.steps)}, confidence={plan.confidence}, "
            f"plan_type={plan.plan_type}, blockers={len(decision.blockers)}"
        ),
        data={
            "action_plan": plan.model_dump(),
            "blockers": [b.model_dump() for b in decision.blockers],
        },
    )

    log_event(
        run_id,
        "decision_made",
        "success" if decision.path == "auto_execute"
        else "requires_review" if decision.path == "approval"
        else "blocked",
        f"path={decision.path}: {decision.reason}",
        data={"decision": decision.model_dump()},
    )

    state = CaseState(
        run_id=run_id,
        original_input=OriginalInput(
            email_text=text,
            subject=subject,
            attachments=attachments,
        ),
        extracted_fields=fields,
        decision=decision,
        reply_draft=reply_draft,
        approval_state=_new_approval_state(decision, fields),
        execution_state=ExecutionState(status="not_started"),
    )
    save_case(state)
    return state


def _new_approval_state(decision, fields) -> ApprovalState:
    state = ApprovalState(
        status="pending" if decision.approval_required else "not_required",
    )
    if state.status == "pending":
        apply_sla(state, severity=fields.severity)
    return state


def analyze_case_with_compat(
    email_text: str,
    subject: str = "",
    attachments: Optional[List[Attachment]] = None,
) -> dict:
    """Convenience wrapper that returns the flattened compat payload."""
    state = analyze_case(email_text, subject, attachments)
    payload = _flatten_compat(state)
    payload["system_profile"] = build_system_profile().model_dump()
    return payload


# ---------------------------------------------------------------------------
# execute
# ---------------------------------------------------------------------------

import threading  # noqa: E402

# Per-run_id re-entrant lock. Guards against concurrent /execute hitting the
# same case twice (double-ticket, double-notify). Scoped to a single process —
# multi-worker deployments would need a DB advisory lock instead, tracked as P2.
_exec_locks: Dict[str, threading.Lock] = {}
_exec_locks_mu = threading.Lock()


def _lock_for(run_id: str) -> threading.Lock:
    with _exec_locks_mu:
        lk = _exec_locks.get(run_id)
        if lk is None:
            lk = threading.Lock()
            _exec_locks[run_id] = lk
        return lk


def execute_case(run_id: str) -> CaseState:
    """
    Synchronous execute. Shared by /execute endpoint and email ingestion pipeline.

    Idempotency: holds a per-run_id lock for the whole transition, and
    short-circuits if execution_state.status already indicates a terminal state.
    """
    from core.state.case_state import load_case

    with _lock_for(run_id):
        return _execute_case_locked(run_id)


def _execute_case_locked(run_id: str) -> CaseState:
    from core.state.case_state import load_case

    state = load_case(run_id)
    if state is None:
        raise ValueError(f"run_id={run_id} not found")

    system_profile = build_system_profile()

    # Idempotency short-circuit — if already executed or blocked, return the
    # saved terminal state instead of running side-effects again.
    if state.execution_state.status in ("executed", "failed"):
        log_event(
            run_id, "execution_skipped", "success",
            f"already {state.execution_state.status}, returning cached state",
            data={"status": state.execution_state.status},
        )
        return state

    log_event(
        run_id, "execution_requested", "success",
        f"path={state.decision.path}, mode={system_profile.execution_mode}",
        data={
            "path": state.decision.path,
            "system_profile": system_profile.model_dump(),
        },
    )

    block_msg = None
    if state.decision.path != "auto_execute":
        block_msg = f"当前 path={state.decision.path}，不允许执行"
    elif state.extracted_fields.issue_type == "unknown":
        block_msg = "issue_type=unknown，无法安全执行"
    elif not state.extracted_fields.account_id:
        block_msg = "缺少 account_id，无法关联客户"

    if block_msg:
        state.execution_state = ExecutionState(status="blocked", message=block_msg)
        save_case(state)
        log_event(run_id, "execution_blocked", "blocked", block_msg, data={"reason": block_msg})
        log_event(
            run_id, "execution_completed", "blocked", block_msg,
            data={"execution_state": state.execution_state.model_dump()},
        )
        return state

    if system_profile.execution_mode == "dry_run":
        state.execution_state = ExecutionState(
            status="blocked",
            message="系统当前处于 dry_run 模式，仅生成计划，不执行外部动作",
        )
        save_case(state)
        log_event(
            run_id,
            "execution_dry_run",
            "blocked",
            state.execution_state.message,
            data={
                "execution_state": state.execution_state.model_dump(),
                "system_profile": system_profile.model_dump(),
            },
        )
        return state

    if system_profile.execution_mode == "assisted":
        state.execution_state = ExecutionState(
            status="blocked",
            message="系统当前处于 assisted 模式，需由人工确认后再执行计划",
        )
        save_case(state)
        log_event(
            run_id,
            "execution_waiting_for_human",
            "blocked",
            state.execution_state.message,
            data={
                "execution_state": state.execution_state.model_dump(),
                "system_profile": system_profile.model_dump(),
            },
        )
        return state

    log_event(run_id, "execution_validated", "success", "参数校验通过，允许执行")

    # ---- plan-driven execution ----
    # Fall back to a synthesized plan only if analyze didn't build one
    # (old CaseStates on disk from before the plan field existed).
    plan = state.decision.action_plan
    if plan is None or not plan.steps:
        from action_planner import build_action_plan
        plan = build_action_plan(state.extracted_fields, case_id=run_id,
                                 llm_advice=state.decision.llm_advice)
        state.decision.action_plan = plan

    adapter_registry = create_default_registry()
    step_outputs: Dict[str, Dict[str, Any]] = {}

    for idx, step in enumerate(plan.steps):
        # resolve ${steps.<action>.<key>} placeholders from earlier outputs
        payload = _resolve_step_payload(step.payload, step_outputs)

        try:
            adapter = adapter_registry.get(step.adapter)
        except Exception as e:
            state.execution_state.status = "failed"
            state.execution_state.message = f"adapter '{step.adapter}' 未注册：{e}"
            save_case(state)
            log_event(
                run_id, "execution_completed", "failed",
                state.execution_state.message,
                data={"execution_state": state.execution_state.model_dump()},
            )
            return state

        request = AdapterRequest(
            action=step.action, case_id=run_id, payload=payload,
        )
        resp = adapter.execute(request)
        state.execution_state.adapter_calls.append(
            AdapterCall(
                adapter=adapter.name,
                input=payload,
                output=resp.result or {},
                latency_ms=resp.latency_ms or 0.0,
                success=resp.success,
                error=resp.error,
            )
        )
        log_event(
            run_id, "adapter_called",
            "success" if resp.success else "failed",
            f"step[{idx}] {adapter.name}.{step.action} ({resp.latency_ms}ms)",
            data={
                "step_id": step.step_id,
                "action": step.action,
                "result": resp.result,
                "error": resp.error,
            },
        )

        if not resp.success:
            state.execution_state.status = "failed"
            state.execution_state.message = f"{step.action} 失败：{resp.error}"
            save_case(state)
            log_event(
                run_id, "execution_completed", "failed",
                state.execution_state.message,
                data={"execution_state": state.execution_state.model_dump()},
            )
            return state

        step_outputs[step.action] = resp.result or {}
        state.execution_state.executed_actions.append(step.action)

        # opportunistic surface fields for backward compat with older UI
        if step.action == "create_ticket":
            state.execution_state.ticket_id = (resp.result or {}).get("ticket_id", "")
        elif step.action == "notify_team":
            state.execution_state.notification_id = (resp.result or {}).get("notification_id", "")
        elif step.action == "send_customer_reply":
            state.execution_state.reply_id = (resp.result or {}).get("reply_id", "")

    state.execution_state.status = "executed"
    state.execution_state.message = (
        f"执行成功：{len(plan.steps)} 个步骤 ({', '.join(state.execution_state.executed_actions)})"
    )
    save_case(state)

    log_event(
        run_id, "execution_completed", "success",
        f"actions={state.execution_state.executed_actions}",
        data={"execution_state": state.execution_state.model_dump()},
    )
    return state


# ---------------------------------------------------------------------------
# plan helpers
# ---------------------------------------------------------------------------

_PLACEHOLDER_RE = None


def _resolve_step_payload(
    payload: Dict[str, Any],
    step_outputs: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Replace ${steps.<action_name>.<key>} tokens in string values with the
    corresponding field from an earlier step's output. Non-string values and
    unresolved tokens pass through unchanged so the adapter can decide how
    to treat them.
    """
    import re
    global _PLACEHOLDER_RE
    if _PLACEHOLDER_RE is None:
        _PLACEHOLDER_RE = re.compile(r"\$\{steps\.([\w]+)\.([\w]+)\}")

    def _sub(val: Any) -> Any:
        if not isinstance(val, str):
            return val
        def _repl(m):
            action, key = m.group(1), m.group(2)
            out = step_outputs.get(action, {})
            if key in out:
                return str(out[key])
            return m.group(0)  # leave token if unresolved
        return _PLACEHOLDER_RE.sub(_sub_to_str := _repl, val) if "${" in val else val

    return {k: _sub(v) for k, v in payload.items()}
