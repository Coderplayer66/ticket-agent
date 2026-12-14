# tests/test_idempotency.py

import pytest
import os
import hashlib


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    import core.storage.database as db_module
    monkeypatch.setattr(db_module, "DB_PATH", str(tmp_path / "test.db"))
    db_module.init_db()
    return db_module


def test_make_email_hash_deterministic():
    """相同输入产生相同 hash（幂等）"""
    from core.ingestion.dedup import make_email_hash
    h1 = make_email_hash("user@test.com", "Login Issue", "Mon 15 Mar 2024")
    h2 = make_email_hash("user@test.com", "Login Issue", "Mon 15 Mar 2024")
    assert h1 == h2
    assert len(h1) == 16


def test_make_email_hash_case_insensitive_sender():
    """发件人大小写不影响 hash"""
    from core.ingestion.dedup import make_email_hash
    h1 = make_email_hash("USER@TEST.COM", "Subject", "date")
    h2 = make_email_hash("user@test.com", "Subject", "date")
    assert h1 == h2


def test_is_email_processed_false_initially(tmp_db):
    """初始状态：未处理"""
    assert tmp_db.is_email_processed("hash_abc") is False


def test_mark_and_check_processed(tmp_db):
    """mark 后查询返回 True"""
    tmp_db.save_case_state({
        "run_id": "case_001",
        "status": "analyzed",
        "original_input": {"email_text": "t", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })
    tmp_db.mark_email_processed("hash_001", "case_001", "a@b.com", "Subject")
    assert tmp_db.is_email_processed("hash_001") is True


def test_get_case_id_by_hash(tmp_db):
    """mark 后能正确取回 case_id"""
    tmp_db.save_case_state({
        "run_id": "case_xyz",
        "status": "analyzed",
        "original_input": {"email_text": "test", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })
    tmp_db.mark_email_processed("hash_002", "case_xyz")
    assert tmp_db.get_case_id_by_hash("hash_002") == "case_xyz"


def test_get_case_id_by_hash_not_found(tmp_db):
    """不存在的 hash 返回 None"""
    assert tmp_db.get_case_id_by_hash("nonexistent") is None


def test_mark_processed_idempotent(tmp_db):
    """重复 mark 同一个 hash 不报错（INSERT OR IGNORE）"""
    tmp_db.save_case_state({
        "run_id": "case_dup",
        "status": "analyzed",
        "original_input": {"email_text": "t", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })
    tmp_db.mark_email_processed("hash_dup", "case_dup")
    tmp_db.mark_email_processed("hash_dup", "case_dup")  # 第二次不报错
    assert tmp_db.is_email_processed("hash_dup") is True


def test_dedup_backward_compat(tmp_db, monkeypatch):
    """旧的 is_processed / mark_processed 调用方式仍然有效"""
    import core.ingestion.dedup as dedup_module
    import core.storage.database as db_module
    monkeypatch.setattr(db_module, "DB_PATH", tmp_db.DB_PATH)

    db_module.save_case_state({
        "run_id": "case_compat",
        "status": "analyzed",
        "original_input": {"email_text": "t", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })

    assert dedup_module.is_processed("compat_hash") is False
    dedup_module.mark_processed("compat_hash", "case_compat")
    assert dedup_module.is_processed("compat_hash") is True


def test_different_hashes_independent(tmp_db):
    """不同 hash 互不影响"""
    tmp_db.save_case_state({
        "run_id": "case_a",
        "status": "analyzed",
        "original_input": {"email_text": "t", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })
    tmp_db.mark_email_processed("hash_a", "case_a")
    assert tmp_db.is_email_processed("hash_a") is True
    assert tmp_db.is_email_processed("hash_b") is False
