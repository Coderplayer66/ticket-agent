"""
ActionPlan builder — turns (ExtractedFields, Decision context) into a structured
plan the runtime can execute step-by-step.

Design contract:
    - plan is built for EVERY case, regardless of path. For non-auto paths,
      the plan is a preview (what the agent *would* do on approval).
    - steps are adapter-agnostic at definition time; the runtime resolves the
      adapter name through AdapterRegistry at execute time.
    - confidence is a simple composite (data completeness * rule/LLM agreement),
      bounded to [0, 1]. It is advisory — not a decision gate.
    - requires_fields mirrors the runtime's pre-execute check so the UI can
      tell the reviewer exactly what to fill in.

Scope of this first version: one templated plan per issue_type; two steps
(ticket + notification). The `adapter` field is resolved from env at execute
time (NOTIFICATION_ADAPTER), defaulting to "mock".
"""
import os
import uuid
from typing import Dict, List, Optional

from core.adapters.reply_config import get_reply_adapter_name
from core.state.case_state import ActionPlan, ActionStep, ExtractedFields, ReplyDraft
from runtime_settings import get_runtime_setting


# Fields required for a safe ticket creation. Keep small and explicit — these
# are the same pre-execute gates `execute_case` applies.
_REQUIRED_FOR_TICKET = ("account_id",)


def _step_id() -> str:
    return f"step-{uuid.uuid4().hex[:8]}"


def _default_adapter() -> str:
    return get_runtime_setting("notification_adapter", "NOTIFICATION_ADAPTER", "mock")


def _compute_confidence(
    fields: ExtractedFields,
    llm_advice: Optional[Dict] = None,
) -> float:
    """
    Composite confidence.
        base       = 0.6
        +0.2 if issue_type != "unknown"
        +0.1 if account_id present
        +0.1 if LLM and rules agree
        -0.2 if missing_fields present
        -0.3 if LLM-rules disagree on a decision-load-bearing field
    Clamped to [0, 1].
    """
    score = 0.6
    if fields.issue_type and fields.issue_type != "unknown":
        score += 0.2
    if fields.account_id:
        score += 0.1
    if fields.missing_fields:
        score -= 0.2
    if llm_advice:
        agreement = llm_advice.get("agreement")
        if agreement == "agree":
            score += 0.1
        elif agreement == "disagree":
            score -= 0.3
    return max(0.0, min(1.0, round(score, 2)))


def build_action_plan(
    fields: ExtractedFields,
    case_id: str,
    llm_advice: Optional[Dict] = None,
    reply_draft: Optional[ReplyDraft] = None,
) -> ActionPlan:
    """
    Build the canonical two-step plan: create_ticket -> notify_team.

    Payloads are snapshotted at plan time so the audit log captures what the
    agent intended to send, even if fields mutate later (they shouldn't, but
    this keeps plan vs. execution cleanly separable).
    """
    adapter_name = _default_adapter()

    issue_templates = {
        "refund_request": {
            "plan_type": "financial_review",
            "expected_outcome": "Collect enough context for a human to approve or reject the refund safely.",
            "human_checkpoints": [
                "Confirm refund policy and prior billing history before execution.",
                "Verify customer identity from account_id or a trusted channel.",
            ],
        },
        "api_timeout": {
            "plan_type": "incident_response",
            "expected_outcome": "Open an incident-style ticket and notify the team with urgency context.",
            "human_checkpoints": [
                "Validate whether impact is widespread before customer-facing commitments.",
            ],
        },
        "dashboard_issue": {
            "plan_type": "service_recovery",
            "expected_outcome": "Create a recoverable support ticket and notify the owner team quickly.",
            "human_checkpoints": [],
        },
    }
    template = issue_templates.get(
        fields.issue_type,
        {
            "plan_type": "standard",
            "expected_outcome": "Create a support ticket and notify the responsible team.",
            "human_checkpoints": [],
        },
    )

    ticket_step = ActionStep(
        step_id=_step_id(),
        adapter=adapter_name,
        action="create_ticket",
        payload={
            "issue_type": fields.issue_type,
            "account_id": fields.account_id,
            "issue_summary": fields.issue_summary,
            "severity": fields.severity,
        },
        preconditions=[
            "issue_type != unknown",
            "account_id is not empty",
        ],
        reversible=False,  # closing/voiding a ticket is a separate action
    )

    # notification step uses a placeholder ticket_id that execute_case resolves
    # from the previous step's output. Documenting this as a runtime binding.
    notify_step = ActionStep(
        step_id=_step_id(),
        adapter=adapter_name,
        action="notify_team",
        payload={
            "issue_type": fields.issue_type,
            "severity": fields.severity,
            "issue_summary": fields.issue_summary,
            "ticket_id": "${steps.create_ticket.ticket_id}",
        },
        preconditions=["create_ticket step succeeded"],
        reversible=True,   # notifications can be amended/redacted
    )

    requires_fields: List[str] = []
    for name in _REQUIRED_FOR_TICKET:
        if not getattr(fields, name, ""):
            requires_fields.append(name)
    if fields.issue_type == "unknown":
        requires_fields.append("issue_type")

    confidence = _compute_confidence(fields, llm_advice)

    rationale_parts = [
        f"基于 issue_type={fields.issue_type}、severity={fields.severity} 的标准处理流程",
    ]
    if llm_advice and llm_advice.get("agreement") == "agree":
        rationale_parts.append("LLM 与规则一致")
    if requires_fields:
        rationale_parts.append(f"待补全字段：{', '.join(requires_fields)}")
    rationale = "；".join(rationale_parts)

    steps = [ticket_step, notify_step]
    if reply_draft and reply_draft.enabled and not reply_draft.requires_human_review:
        steps.append(
            ActionStep(
                step_id=_step_id(),
                adapter=get_reply_adapter_name(),
                action="send_customer_reply",
                payload={
                    "to_email": fields.email,
                    "subject": reply_draft.subject,
                    "body": reply_draft.body,
                    "mode": reply_draft.mode,
                    "confidence": reply_draft.confidence,
                },
                preconditions=[
                    "create_ticket step succeeded",
                    "reply draft is approved for auto-send",
                ],
                reversible=True,
            )
        )

    return ActionPlan(
        steps=steps,
        confidence=confidence,
        plan_rationale=rationale,
        requires_fields=requires_fields,
        plan_type=template["plan_type"],
        expected_outcome=template["expected_outcome"],
        human_checkpoints=list(template["human_checkpoints"]),
    )


def render_recommended_action(plan: ActionPlan) -> str:
    """Legacy compat: a short label summarizing plan for older UI/payloads."""
    if not plan.steps:
        return "no_action"
    return " -> ".join(f"{s.adapter}.{s.action}" for s in plan.steps)
