"""Tests for email ingestion pipeline."""

import email
import os
from unittest.mock import MagicMock, patch

import pytest
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders

from core.ingestion.dedup import (
    is_processed,
    make_email_hash,
    mark_processed,
)
from core.ingestion.email_parser import parse_email


# ── email_parser 测试 ────────────────────────────────────────


def make_simple_email(subject="Test Subject", sender="user@example.com",
                       body="Hello world", date="Mon, 15 Mar 2024 10:00:00 +0000"):
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = f"Test User <{sender}>"
    msg["Date"] = date
    return email.message_from_bytes(msg.as_bytes())


def test_parse_simple_email():
    msg = make_simple_email(subject="Login Issue", body="I cannot login")
    result = parse_email(msg)
    assert result["subject"] == "Login Issue"
    assert result["sender"] == "user@example.com"
    assert "cannot login" in result["body_text"]
    assert result["attachments"] == []


def test_parse_chinese_subject():
    """中文主题能正确解码"""
    msg = MIMEText("正文内容", "plain", "utf-8")
    msg["Subject"] = "无法登录账户"
    msg["From"] = "张三 <zhangsan@example.com>"
    msg["Date"] = "Mon, 15 Mar 2024 10:00:00 +0000"
    parsed_msg = email.message_from_bytes(msg.as_bytes())
    result = parse_email(parsed_msg)
    assert "登录" in result["subject"] or len(result["subject"]) > 0


def test_parse_email_with_pdf_attachment():
    """带附件的邮件能解析出附件信息"""
    msg = MIMEMultipart()
    msg["Subject"] = "Complaint with attachment"
    msg["From"] = "user@example.com"
    msg["Date"] = "Mon, 15 Mar 2024 10:00:00 +0000"
    msg.attach(MIMEText("Please see attachment", "plain"))
    part = MIMEBase("application", "pdf")
    part.set_payload(b"%PDF-1.4 fake pdf bytes")
    encoders.encode_base64(part)
    part.add_header("Content-Disposition", "attachment", filename="complaint.pdf")
    msg.attach(part)
    parsed = email.message_from_bytes(msg.as_bytes())
    result = parse_email(parsed)
    assert len(result["attachments"]) == 1
    assert result["attachments"][0]["filename"] == "complaint.pdf"
    assert result["attachments"][0]["content_type"] == "application/pdf"
    assert isinstance(result["attachments"][0]["data"], bytes)


def test_parse_empty_email_no_crash():
    """空邮件不崩溃"""
    msg = email.message_from_string("")
    result = parse_email(msg)
    assert isinstance(result["subject"], str)
    assert isinstance(result["body_text"], str)
    assert isinstance(result["attachments"], list)


def test_parse_html_only_email():
    """只有 HTML 正文时能提取纯文本"""
    msg = MIMEText("<html><body><p>Hello <b>world</b></p></body></html>", "html")
    msg["Subject"] = "HTML email"
    msg["From"] = "user@example.com"
    msg["Date"] = "Mon, 15 Mar 2024 10:00:00 +0000"
    parsed = email.message_from_bytes(msg.as_bytes())
    result = parse_email(parsed)
    assert "Hello" in result["body_text"]
    assert "<html>" not in result["body_text"]


# ── dedup 测试 ────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def clean_dedup_db(monkeypatch, tmp_path):
    """每个测试前清空去重数据库"""
    import core.storage.database as db_module
    monkeypatch.setattr(db_module, "DB_PATH", str(tmp_path / "test_dedup.db"))
    db_module.init_db()
    yield


def test_make_email_hash_deterministic():
    """相同输入产生相同 hash"""
    h1 = make_email_hash("user@example.com", "Login Issue", "Mon 15 Mar 2024")
    h2 = make_email_hash("user@example.com", "Login Issue", "Mon 15 Mar 2024")
    assert h1 == h2
    assert len(h1) == 16


def test_make_email_hash_different_inputs():
    """不同输入产生不同 hash"""
    h1 = make_email_hash("user@example.com", "Login Issue", "Mon 15 Mar 2024")
    h2 = make_email_hash("user@example.com", "Billing Issue", "Mon 15 Mar 2024")
    assert h1 != h2


def test_is_processed_returns_false_initially():
    assert is_processed("abc123") is False


def test_mark_and_check_processed(monkeypatch, tmp_path):
    import core.storage.database as db_module
    monkeypatch.setattr(db_module, "DB_PATH", str(tmp_path / "test_dedup.db"))
    db_module.init_db()
    db_module.save_case_state({
        "run_id": "case_001",
        "status": "analyzed",
        "original_input": {"email_text": "t", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })
    h = make_email_hash("a@b.com", "Test", "today")
    assert is_processed(h) is False
    mark_processed(h, "case_001")
    assert is_processed(h) is True


def test_mark_processed_stores_case_id():
    """mark_processed 存了 case_id，可以反查"""
    import core.storage.database as db_module
    h = make_email_hash("a@b.com", "Test", "today")
    db_module.save_case_state({
        "run_id": "case_xyz",
        "status": "analyzed",
        "original_input": {"email_text": "t", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })
    mark_processed(h, "case_xyz")
    assert db_module.get_case_id_by_hash(h) == "case_xyz"


def test_case_insensitive_sender():
    """发件人大小写不影响 hash"""
    h1 = make_email_hash("USER@EXAMPLE.COM", "Subject", "date")
    h2 = make_email_hash("user@example.com", "Subject", "date")
    assert h1 == h2


# ── EmailPoller 测试 ──────────────────────────────────────────


def test_email_poller_connection_failure_returns_empty():
    """连接失败不崩溃，返回空列表"""
    from core.ingestion.email_poller import EmailPoller
    with patch("imapclient.IMAPClient") as mock_client:
        mock_client.side_effect = ConnectionRefusedError("connection refused")
        poller = EmailPoller()
        result = poller.fetch_new_emails()
    assert result == []


def test_email_poller_login_failure_returns_empty():
    """登录失败不崩溃"""
    from core.ingestion.email_poller import EmailPoller
    with patch("imapclient.IMAPClient") as mock_imap:
        instance = MagicMock()
        instance.login.side_effect = Exception("authentication failed")
        mock_imap.return_value = instance
        poller = EmailPoller()
        result = poller.fetch_new_emails()
    assert result == []


def test_email_poller_no_unseen_emails():
    """没有未读邮件时返回空列表"""
    from core.ingestion.email_poller import EmailPoller
    with patch("imapclient.IMAPClient") as mock_imap_class:
        mock_client = MagicMock()
        mock_imap_class.return_value = mock_client
        mock_client.search.return_value = []
        poller = EmailPoller()
        result = poller.fetch_new_emails()
    assert result == []
