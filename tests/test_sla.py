"""
Tests for approval SLA: deadline computation, overdue detection,
and severity-based SLA differentiation.
"""
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.state.case_state import ApprovalState
from sla import apply_sla, case_is_overdue, is_overdue, sla_minutes_for


def test_sla_minutes_high_less_than_low():
    assert sla_minutes_for("high") < sla_minutes_for("medium") < sla_minutes_for("low")


def test_apply_sla_populates_deadline():
    s = ApprovalState(status="pending")
    apply_sla(s, severity="high")
    assert s.created_at is not None
    assert s.deadline_at is not None
    assert s.sla_minutes == sla_minutes_for("high")
    # deadline is in the future
    deadline = datetime.fromisoformat(s.deadline_at)
    assert deadline > datetime.now(timezone.utc)


def test_not_overdue_when_deadline_in_future():
    s = ApprovalState(status="pending")
    apply_sla(s, severity="low")  # 8h default — definitely future
    assert is_overdue(s) is False


def test_overdue_when_deadline_in_past():
    s = ApprovalState(status="pending")
    # Manually set a deadline an hour ago
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    s.deadline_at = past.isoformat()
    s.sla_minutes = 30
    assert is_overdue(s) is True


def test_not_overdue_when_not_pending():
    s = ApprovalState(status="approved")
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    s.deadline_at = past.isoformat()
    # approved cases are no longer waiting — not overdue no matter how old
    assert is_overdue(s) is False


def test_not_overdue_when_no_deadline():
    s = ApprovalState(status="pending")
    assert is_overdue(s) is False


def test_deterministic_check_with_injected_time():
    s = ApprovalState(status="pending")
    deadline = datetime(2026, 1, 1, tzinfo=timezone.utc)
    s.deadline_at = deadline.isoformat()
    # At exactly the deadline — overdue
    assert is_overdue(s, at=deadline) is True
    # One second before — not overdue
    assert is_overdue(s, at=deadline - timedelta(seconds=1)) is False
