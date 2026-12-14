"""
CaseState — the single source of truth for one ticket run.

Schema is versioned so that future migrations (LLM-sourced fields, persisted store,
event-sourcing) can evolve the contract without silent breakage. SCHEMA_VERSION is
embedded in every serialized CaseState.

Each endpoint is a state transition: load → mutate → save → return the full state.
audit_log is the *history* of transitions; case_store holds the *current snapshot*.
The event log is structured enough to reconstruct state (see scripts/replay.py).
"""
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


SCHEMA_VERSION = "1.0"


# ========== sub-objects ==========

class Attachment(BaseModel):
    filename: str
    content_type: str
    size_bytes: int
    storage_ref: str
    extracted_text: Optional[str] = None


class OriginalInput(BaseModel):
    email_text: str
    subject: str = ""
    attachments: List[Attachment] = Field(default_factory=list)


FieldSource = Literal["rule", "llm", "human_override", "unset"]


class ExtractedFields(BaseModel):
    """
    Extracted facts about the ticket. Each field carries a `source` tag in
    `field_sources` so downstream consumers (eval, audit, UI) can distinguish
    rule-derived vs LLM-derived vs human-override values.
    """
    issue_type: str = "unknown"
    severity: str = "low"
    product_area: str = "未知"
    issue_summary: str = ""
    evidence_summary: str = "未提取到附件证据"

    account_id: str = ""
    email: str = ""
    domain: str = ""
    company_name: str = ""
    plan: str = ""
    customer_name: str = ""

    missing_fields: List[str] = Field(default_factory=list)
    classification_rules: List[str] = Field(default_factory=list)

    # Attachment metadata: list of dicts with keys filename, content_type, size_bytes, has_text
    attachment_metadata: List[Dict[str, Any]] = Field(default_factory=list)
    has_unreadable_attachment: bool = False  # True when image/unsupported file is present

    # Per-field provenance. Keys are the field names above; values describe origin.
    field_sources: Dict[str, FieldSource] = Field(default_factory=dict)


class ActionStep(BaseModel):
    """One executable step in an ActionPlan.

    The adapter name + action name together resolve at execute time through
    the AdapterRegistry. `payload` is the concrete arguments; `preconditions`
    list human-readable gates the runtime must satisfy before running this step
    (e.g. "account_id is not empty"). `reversible` is advisory metadata for
    future rollback/dry-run support.
    """
    adapter: str  # adapter registry key, e.g. "mock", "slack"
    action: str   # action name the adapter recognizes, e.g. "create_ticket"
    payload: Dict[str, Any] = Field(default_factory=dict)
    preconditions: List[str] = Field(default_factory=list)
    reversible: bool = False
    step_id: str = ""  # stable identifier for audit; generated at build time


class ActionPlan(BaseModel):
    """The agent's structured plan. Consumed by /execute step-by-step."""
    steps: List[ActionStep] = Field(default_factory=list)
    confidence: float = 0.0           # 0..1, derived from rule+LLM agreement and data completeness
    plan_rationale: str = ""           # 1-2 sentence human-readable justification
    requires_fields: List[str] = Field(default_factory=list)  # fields that must be non-empty before execute
    plan_type: str = "standard"
    expected_outcome: str = ""
    human_checkpoints: List[str] = Field(default_factory=list)


class ReplyDraft(BaseModel):
    """Customer-facing reply proposed by the agent."""
    enabled: bool = False
    mode: Literal["none", "rag_reply", "llm_reply", "draft_for_human", "template_fallback"] = "none"
    subject: str = ""
    body: str = ""
    confidence: float = 0.0
    requires_human_review: bool = True
    sources: List[str] = Field(default_factory=list)
    rationale: str = ""
    regeneration_prompt: str = ""
    reasoning_summary: str = ""
    thinking_trace: List[str] = Field(default_factory=list)


class Blocker(BaseModel):
    """One concrete reason the path is not auto_execute.

    Reviewers see these as a checklist. Machine-readable `code` lets the UI
    pick the right remediation widget; `label` is the copy shown to humans.
    """
    code: str       # e.g. "missing_field", "high_severity", "llm_divergence", "high_risk_keyword"
    label: str      # human-readable; may be rendered as a checkbox item
    severity: Literal["info", "warn", "block"] = "warn"
    field: Optional[str] = None     # when code == "missing_field"
    details: Optional[Dict[str, Any]] = None


class Decision(BaseModel):
    path: Literal["auto_execute", "approval", "block"] = "block"
    recommended_action: str = ""        # legacy short label, derived from action_plan
    risk_level: str = ""
    reason: str = ""
    approval_required: bool = False
    should_auto_execute: bool = False

    is_high_risk: bool = False
    high_risk_reasons: List[str] = Field(default_factory=list)

    decision_rules: List[str] = Field(default_factory=list)
    matched_rules: List[str] = Field(default_factory=list)

    # Policy-engine routing detail (optional, for audit/UI)
    routing: Optional[Dict[str, Any]] = None

    # LLM-as-advisor comparison against rules. Populated when LLM extraction ran.
    # agreement: "agree" | "disagree" | "llm_only" | "rules_only" | "no_advice"
    # divergences: list of {field, rule_value, llm_value} entries
    # forced_approval: true when a disagreement downgraded auto_execute -> approval
    llm_advice: Optional[Dict[str, Any]] = None

    # LLM holistic path reasoning — populated when LLM is enabled.
    # recommended_path: "auto_execute" | "approval" | "block"
    # confidence: "high" | "medium" | "low"
    # reasoning: plain-text explanation from LLM
    # agrees_with_rules: bool — whether LLM and rule engine agreed on path
    llm_path_reasoning: Optional[Dict[str, Any]] = None

    # Agent's structured plan — the thing /execute actually runs.
    action_plan: Optional[ActionPlan] = None

    # Concrete, actionable reasons path != auto_execute. Empty when path == auto_execute.
    blockers: List[Blocker] = Field(default_factory=list)


ApprovalStatus = Literal["not_required", "pending", "approved", "rejected"]


class ApprovalState(BaseModel):
    status: ApprovalStatus = "not_required"
    review_note: str = ""
    overrides: Dict[str, str] = Field(default_factory=dict)
    decided_at: Optional[str] = None

    # SLA — when status=="pending", how long the human has to act.
    # ISO-8601 strings so JSON-serialization stays trivial.
    created_at: Optional[str] = None
    deadline_at: Optional[str] = None
    sla_minutes: Optional[int] = None


class AdapterCall(BaseModel):
    """One invocation through the adapter registry. Carried on ExecutionState so
    replay and post-mortem can see exactly what the system sent and got back."""
    adapter: str
    input: Dict[str, Any] = Field(default_factory=dict)
    output: Dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = 0.0
    started_at: Optional[str] = None
    success: bool = True
    error: Optional[str] = None


ExecutionStatus = Literal["not_started", "executed", "blocked", "failed"]


class ExecutionState(BaseModel):
    status: ExecutionStatus = "not_started"
    executed_actions: List[str] = Field(default_factory=list)
    ticket_id: str = ""
    notification_id: str = ""
    reply_id: str = ""
    message: str = ""
    adapter_calls: List[AdapterCall] = Field(default_factory=list)


class CaseState(BaseModel):
    schema_version: str = SCHEMA_VERSION
    run_id: str
    original_input: OriginalInput
    extracted_fields: ExtractedFields
    decision: Decision
    reply_draft: ReplyDraft = Field(default_factory=ReplyDraft)
    approval_state: ApprovalState = Field(default_factory=ApprovalState)
    execution_state: ExecutionState = Field(default_factory=ExecutionState)


# ========== persistent store (SQLite) ==========

from collections import OrderedDict

from core.storage.database import init_db, save_case_state, load_case_state, list_case_states


# LRU-bounded hot cache. SQLite is the source of truth; cache only avoids
# re-deserializing the JSON blob on hot reads.
_CASE_CACHE_MAX = 512
_case_cache: "OrderedDict[str, CaseState]" = OrderedDict()


def _cache_put(state: CaseState) -> None:
    _case_cache[state.run_id] = state
    _case_cache.move_to_end(state.run_id)
    if len(_case_cache) > _CASE_CACHE_MAX:
        _case_cache.popitem(last=False)


def save_case(state: CaseState) -> None:
    """Persist CaseState to SQLite and update in-memory cache."""
    _cache_put(state)
    save_case_state(state.model_dump())


def load_case(run_id: str) -> Optional[CaseState]:
    """Load CaseState from cache or SQLite."""
    if run_id in _case_cache:
        _case_cache.move_to_end(run_id)
        return _case_cache[run_id]
    data = load_case_state(run_id)
    if data is None:
        return None
    state = CaseState(**data)
    _cache_put(state)
    return state


def list_cases() -> List[dict]:
    """Return case summaries from DB (not full CaseState objects)."""
    return list_case_states()


def reset_store() -> None:
    """Test helper. Do not call in request paths."""
    _case_cache.clear()
    init_db()
