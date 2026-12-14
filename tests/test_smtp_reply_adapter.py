import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.adapters.smtp_reply_adapter import SMTPReplyAdapter


def test_smtp_reply_adapter_reads_mailtrap_aliases(monkeypatch):
    monkeypatch.setenv("MAILTRAP_SMTP_HOST", "sandbox.smtp.mailtrap.io")
    monkeypatch.setenv("MAILTRAP_SMTP_PORT", "2525")
    monkeypatch.setenv("MAILTRAP_SMTP_USER", "user-1")
    monkeypatch.setenv("MAILTRAP_SMTP_PASSWORD", "secret")
    monkeypatch.setenv("MAILTRAP_SMTP_FROM_EMAIL", "support@example.com")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_PORT", raising=False)
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)

    assert SMTPReplyAdapter.is_configured_from_env() is True

    adapter = SMTPReplyAdapter.from_env()

    assert adapter.smtp_host == "sandbox.smtp.mailtrap.io"
    assert adapter.smtp_port == 2525
    assert adapter.smtp_user == "user-1"
    assert adapter.smtp_password == "secret"
    assert adapter.from_email == "support@example.com"


def test_smtp_reply_adapter_env_status_marks_missing_password(monkeypatch):
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "agent")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "support@example.com")
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)

    status = SMTPReplyAdapter.env_status()

    assert status["configured"] is False
    assert status["password_present"] is False
    assert status["host"] == "smtp.example.com"
