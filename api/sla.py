"""
Approval SLA policy — how long a pending case may sit before it's 'overdue'.

Tunable via env vars; defaults are chosen so high-severity cases page humans
fast and low-severity ones don't spam. Overdue detection is lazy (computed at
query time) so we don't need a scheduler for v1. A dedicated escalator worker
can be added in P2.
"""
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from core.state.case_state import ApprovalState, CaseState


def sla_minutes_for(severity: str) -> int:
    """
    Default SLA by severity. Override per-env:
        APPROVAL_SLA_HIGH_MIN   (default 30)
        APPROVAL_SLA_MEDIUM_MIN (default 120)
        APPROVAL_SLA_LOW_MIN    (default 480)
    """
    table = {
        "high": int(os.getenv("APPROVAL_SLA_HIGH_MIN", "30")),
        "medium": int(os.getenv("APPROVAL_SLA_MEDIUM_MIN", "120")),
        "low": int(os.getenv("APPROVAL_SLA_LOW_MIN", "480")),
    }
    return table.get(severity, table["medium"])


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def apply_sla(approval: ApprovalState, severity: str) -> None:
    """Populate SLA fields on an ApprovalState that's transitioning to pending."""
    minutes = sla_minutes_for(severity)
    created = datetime.now(timezone.utc)
    deadline = created + timedelta(minutes=minutes)
    approval.created_at = created.isoformat()
    approval.deadline_at = deadline.isoformat()
    approval.sla_minutes = minutes


def is_overdue(approval: ApprovalState, at: Optional[datetime] = None) -> bool:
    """True iff status==pending and deadline is in the past."""
    if approval.status != "pending":
        return False
    if not approval.deadline_at:
        return False
    now = at or datetime.now(timezone.utc)
    try:
        deadline = datetime.fromisoformat(approval.deadline_at)
    except ValueError:
        return False
    # Normalize naive -> aware UTC for comparison
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    return now >= deadline


def case_is_overdue(case: CaseState, at: Optional[datetime] = None) -> bool:
    return is_overdue(case.approval_state, at=at)
