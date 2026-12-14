"""Tests for the adapter framework: base, mock, slack, registry."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from unittest.mock import MagicMock, patch

import pytest
import requests

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter
from core.adapters.mock_adapter import MockAdapter
from core.adapters.mock_reply_adapter import MockReplyAdapter
from core.adapters.registry import AdapterRegistry, create_default_registry
from core.adapters.smtp_reply_adapter import SMTPReplyAdapter
from core.adapters.slack_adapter import SlackAdapter


# ---------- MockAdapter ----------

class TestMockAdapter:
    def test_execute_returns_success(self) -> None:
        adapter = MockAdapter()
        req = AdapterRequest(action="create_ticket", case_id="RUN-123", payload={})
        resp = adapter.execute(req)

        assert resp.success is True
        assert resp.adapter_name == "mock"
        assert resp.result is not None
        assert resp.latency_ms is not None
        assert isinstance(resp.latency_ms, int)

    def test_execute_returns_ticket_id_for_create_ticket(self) -> None:
        adapter = MockAdapter()
        req = AdapterRequest(action="create_ticket", case_id="RUN-123", payload={})
        resp = adapter.execute(req)

        assert "ticket_id" in (resp.result or {})
        assert (resp.result or {})["ticket_id"].startswith("TICKET-")

    def test_execute_returns_notification_id_for_notify_team(self) -> None:
        adapter = MockAdapter()
        req = AdapterRequest(action="notify_team", case_id="RUN-123", payload={})
        resp = adapter.execute(req)

        assert "notification_id" in (resp.result or {})
        assert (resp.result or {})["notification_id"].startswith("NOTIFY-")

    def test_execute_returns_reply_id_for_send_customer_reply(self) -> None:
        adapter = MockAdapter()
        req = AdapterRequest(action="send_customer_reply", case_id="RUN-123", payload={})
        resp = adapter.execute(req)

        assert "reply_id" in (resp.result or {})
        assert (resp.result or {})["reply_id"].startswith("REPLY-")


class TestMockReplyAdapter:
    def test_execute_returns_reply_id(self) -> None:
        adapter = MockReplyAdapter()
        req = AdapterRequest(action="send_customer_reply", case_id="RUN-123", payload={})
        resp = adapter.execute(req)

        assert resp.success is True
        assert resp.adapter_name == "reply_mock"
        assert "reply_id" in (resp.result or {})


class TestSMTPReplyAdapter:
    def test_execute_fails_when_not_configured(self) -> None:
        adapter = SMTPReplyAdapter(
            smtp_host="",
            smtp_port=587,
            smtp_user="",
            smtp_password="",
            from_email="",
        )
        req = AdapterRequest(
            action="send_customer_reply",
            case_id="RUN-123",
            payload={"to_email": "user@example.com", "subject": "Hi", "body": "Hello"},
        )
        resp = adapter.execute(req)
        assert resp.success is False
        assert "not fully configured" in (resp.error or "")

    def test_execute_sends_when_configured(self) -> None:
        adapter = SMTPReplyAdapter(
            smtp_host="smtp.example.com",
            smtp_port=587,
            smtp_user="bot@example.com",
            smtp_password="secret",
            from_email="bot@example.com",
        )
        req = AdapterRequest(
            action="send_customer_reply",
            case_id="RUN-123",
            payload={"to_email": "user@example.com", "subject": "Hi", "body": "Hello"},
        )
        with patch("smtplib.SMTP") as smtp_cls:
            smtp = smtp_cls.return_value.__enter__.return_value
            resp = adapter.execute(req)
        assert resp.success is True
        assert resp.adapter_name == "smtp_reply"
        smtp.starttls.assert_called_once()
        smtp.login.assert_called_once()
        smtp.send_message.assert_called_once()


# ---------- SlackAdapter ----------

class TestSlackAdapter:
    def _make_adapter(self) -> SlackAdapter:
        return SlackAdapter(webhook_url="https://hooks.slack.com/services/FAKE/URL")

    def test_success_returns_ok(self) -> None:
        adapter = self._make_adapter()
        req = AdapterRequest(
            action="notify_team",
            case_id="RUN-456",
            payload={
                "severity": "high",
                "issue_type": "login_issue",
                "issue_summary": "无法登录",
                "action": "notify",
            },
        )

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "ok"

        with patch("requests.post", return_value=mock_response) as mock_post:
            resp = adapter.execute(req)

        assert resp.success is True
        assert resp.adapter_name == "slack"
        assert resp.latency_ms is not None
        assert isinstance(resp.latency_ms, int)
        mock_post.assert_called_once()
        _, kwargs = mock_post.call_args
        assert "json" in kwargs
        assert kwargs["timeout"] == 5

    def test_timeout_returns_failure(self) -> None:
        adapter = self._make_adapter()
        req = AdapterRequest(
            action="notify_team",
            case_id="RUN-789",
            payload={"severity": "critical"},
        )

        with patch("requests.post", side_effect=requests.Timeout("connection timed out")):
            resp = adapter.execute(req)

        assert resp.success is False
        assert resp.error is not None
        assert "超时" in resp.error or "timed out" in resp.error
        assert resp.latency_ms is not None

    def test_non_200_returns_failure(self) -> None:
        adapter = self._make_adapter()
        req = AdapterRequest(
            action="notify_team",
            case_id="RUN-000",
            payload={"severity": "low"},
        )

        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "bad_request"

        with patch("requests.post", return_value=mock_response):
            resp = adapter.execute(req)

        assert resp.success is False
        assert resp.error is not None
        assert "400" in resp.error
        assert "bad_request" in resp.error


# ---------- Registry ----------

class TestAdapterRegistry:
    def test_get_missing_raises_valueerror(self) -> None:
        registry = AdapterRegistry({"mock": MockAdapter()})
        with pytest.raises(ValueError) as exc_info:
            registry.get("jira")
        assert "jira" in str(exc_info.value)
        assert "mock" in str(exc_info.value)

    def test_list_adapters_returns_names(self) -> None:
        mock = MockAdapter()
        slack = SlackAdapter("https://fake.url")
        registry = AdapterRegistry({"mock": mock, "slack": slack})
        names = registry.list_adapters()
        assert sorted(names) == ["mock", "slack"]

    def test_create_default_registry_always_has_mock(self) -> None:
        registry = create_default_registry()
        assert "mock" in registry.list_adapters()
        assert "reply_mock" in registry.list_adapters()

    def test_create_default_registry_has_slack_when_env_set(self, monkeypatch) -> None:
        monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.com/services/TEST")
        registry = create_default_registry()
        assert "slack" in registry.list_adapters()

    def test_create_default_registry_has_smtp_reply_when_env_set(self, monkeypatch) -> None:
        monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
        monkeypatch.setenv("SMTP_PORT", "587")
        monkeypatch.setenv("SMTP_USER", "bot@example.com")
        monkeypatch.setenv("SMTP_PASSWORD", "secret")
        monkeypatch.setenv("SMTP_FROM_EMAIL", "bot@example.com")
        registry = create_default_registry()
        assert "smtp_reply" in registry.list_adapters()

    def test_create_default_registry_no_slack_without_env(self, monkeypatch) -> None:
        monkeypatch.delenv("SLACK_WEBHOOK_URL", raising=False)
        registry = create_default_registry()
        assert "slack" not in registry.list_adapters()
