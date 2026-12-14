"""Tests for SQLite persistence layer."""

import json
import os
from datetime import datetime

import pytest

import core.storage.database as db_module


@pytest.fixture(autouse=True)
def tmp_db(tmp_path, monkeypatch):
    """Each test gets an isolated temporary database."""
    tmp_db_path = str(tmp_path / "test.db")
    monkeypatch.setattr(db_module, "DB_PATH", tmp_db_path)
    monkeypatch.setattr(db_module, "_DB_DIR", str(tmp_path))
    db_module.init_db()
    yield db_module


def make_fake_case(run_id="RUN-001", path="auto_execute", num_events=0):
    now = datetime.now().isoformat()
    return {
        "schema_version": "1.0",
        "run_id": run_id,
        "original_input": {
            "email_text": "测试邮件内容",
            "subject": "测试主题",
            "attachments": [],
        },
        "extracted_fields": {
            "issue_type": "login_failure",
            "severity": "high",
            "product_area": "登录认证",
            "issue_summary": "测试摘要",
            "evidence_summary": "未提取到附件证据",
            "account_id": "ACC-123",
            "email": "",
            "domain": "",
            "company_name": "",
            "plan": "",
            "customer_name": "",
            "missing_fields": [],
            "classification_rules": [],
            "field_sources": {},
        },
        "decision": {
            "path": path,
            "recommended_action": "create_ticket + notify_team",
            "risk_level": "低",
            "reason": "测试",
            "approval_required": False,
            "should_auto_execute": True,
            "is_high_risk": False,
            "high_risk_reasons": [],
            "decision_rules": [],
            "matched_rules": [],
            "routing": None,
        },
        "approval_state": {
            "status": "not_required",
            "review_note": "",
            "overrides": {},
            "decided_at": None,
        },
        "execution_state": {
            "status": "not_started",
            "executed_actions": [],
            "ticket_id": "",
            "notification_id": "",
            "message": "",
            "adapter_calls": [],
        },
        "created_at": now,
        "updated_at": now,
    }


# ── init_db ───────────────────────────────────────────────────

def test_init_db_idempotent(tmp_db):
    """Repeated init_db calls do not raise."""
    tmp_db.init_db()
    tmp_db.init_db()


def test_init_db_creates_tables(tmp_db):
    """Tables are created by init_db."""
    conn = tmp_db.get_connection()
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    conn.close()
    table_names = [t["name"] for t in tables]
    assert "cases" in table_names
    assert "events" in table_names


# ── save_case_state / load_case_state ────────────────────────

def test_save_and_load_case_state(tmp_db):
    """Saved case can be loaded back with key fields intact."""
    case = make_fake_case("RUN-001", "approval")
    tmp_db.save_case_state(case)
    loaded = tmp_db.load_case_state("RUN-001")
    assert loaded is not None
    assert loaded["run_id"] == "RUN-001"
    assert loaded["decision"]["path"] == "approval"
    assert loaded["extracted_fields"]["account_id"] == "ACC-123"


def test_load_nonexistent_case_returns_none(tmp_db):
    assert tmp_db.load_case_state("RUN-999") is None


def test_save_case_state_update(tmp_db):
    """Re-saving the same run_id updates rather than inserts duplicates."""
    case = make_fake_case("RUN-001", "auto_execute")
    tmp_db.save_case_state(case)
    case["decision"]["path"] = "block"
    tmp_db.save_case_state(case)
    loaded = tmp_db.load_case_state("RUN-001")
    assert loaded["decision"]["path"] == "block"
    conn = tmp_db.get_connection()
    count = conn.execute(
        "SELECT COUNT(*) FROM cases WHERE run_id = 'RUN-001'"
    ).fetchone()[0]
    conn.close()
    assert count == 1


# ── events ────────────────────────────────────────────────────

def test_save_and_load_events(tmp_db):
    """Events are saved and returned in insertion order."""
    tmp_db.save_event("RUN-001", "case_created", "success", "test", {"x": 1}, "2024-01-01T00:00:00")
    tmp_db.save_event("RUN-001", "decision_made", "success", "test2", {"y": 2}, "2024-01-01T00:01:00")
    events = tmp_db.load_events("RUN-001")
    assert len(events) == 2
    assert events[0]["stage"] == "case_created"
    assert events[1]["stage"] == "decision_made"


def test_load_events_empty_for_unknown_case(tmp_db):
    assert tmp_db.load_events("RUN-999") == []


def test_event_payload_preserved(tmp_db):
    """Nested payload survives round-trip."""
    payload = {"latency_ms": 843, "model": "gpt-4o-mini", "nested": {"a": 1}}
    tmp_db.save_event("RUN-001", "llm_extraction", "success", "ok", payload, "2024-01-01T00:00:00")
    events = tmp_db.load_events("RUN-001")
    assert events[0]["data"]["latency_ms"] == 843
    assert events[0]["data"]["nested"]["a"] == 1


# ── list_case_states ──────────────────────────────────────────

def test_list_case_states(tmp_db):
    """list_case_states returns summaries ordered by updated_at DESC."""
    tmp_db.save_case_state(make_fake_case("RUN-001", "auto_execute"))
    tmp_db.save_case_state(make_fake_case("RUN-002", "approval"))
    tmp_db.save_case_state(make_fake_case("RUN-003", "block"))
    result = tmp_db.list_case_states()
    assert len(result) == 3


def test_list_case_states_pagination(tmp_db):
    for i in range(5):
        tmp_db.save_case_state(make_fake_case(f"RUN-{i:03d}", "auto_execute"))
    page1 = tmp_db.list_case_states(limit=3, offset=0)
    page2 = tmp_db.list_case_states(limit=3, offset=3)
    assert len(page1) == 3
    assert len(page2) == 2
    ids1 = {r["run_id"] for r in page1}
    ids2 = {r["run_id"] for r in page2}
    assert ids1.isdisjoint(ids2)


# ── case_exists ───────────────────────────────────────────────

def test_case_exists_true(tmp_db):
    tmp_db.save_case_state(make_fake_case("RUN-001"))
    assert tmp_db.case_exists("RUN-001") is True


def test_case_exists_false(tmp_db):
    assert tmp_db.case_exists("RUN-999") is False


# ── get_stats ─────────────────────────────────────────────────

def test_get_stats(tmp_db):
    tmp_db.save_case_state(make_fake_case("RUN-001", "auto_execute"))
    tmp_db.save_case_state(make_fake_case("RUN-002", "approval"))
    tmp_db.save_event("RUN-001", "case_created", "success", "test", {}, "2024-01-01T00:00:00")
    stats = tmp_db.get_stats()
    assert stats["total_cases"] == 2
    assert stats["total_events"] == 1
    assert "db_path" in stats


# ── data integrity ────────────────────────────────────────────

def test_chinese_content_preserved(tmp_db):
    case = make_fake_case("RUN-001")
    case["original_input"]["email_text"] = "我无法登录账户，非常紧急！"
    case["original_input"]["subject"] = "登录问题-紧急"
    tmp_db.save_case_state(case)
    loaded = tmp_db.load_case_state("RUN-001")
    assert loaded["original_input"]["email_text"] == "我无法登录账户，非常紧急！"
    assert loaded["original_input"]["subject"] == "登录问题-紧急"


def test_none_fields_preserved(tmp_db):
    case = make_fake_case("RUN-001")
    case["decision"]["routing"] = None
    tmp_db.save_case_state(case)
    loaded = tmp_db.load_case_state("RUN-001")
    assert loaded["decision"]["routing"] is None
