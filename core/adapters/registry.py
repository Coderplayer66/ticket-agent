"""Adapter registry — holds adapter instances by name.

Each registered adapter is transparently wrapped in ResilientAdapter (retry +
timeout). The wrapping is opt-out via `ADAPTER_RESILIENCE_DISABLED=1` for
unit tests that want to observe raw adapter behavior.
"""
import os
from typing import Dict, List, Optional

from core.adapters.base import BaseAdapter
from core.adapters.reply_config import get_reply_adapter_name
from core.adapters.resilient import ResilientAdapter, RetryPolicy


def _resilient(adapter: BaseAdapter) -> BaseAdapter:
    if os.getenv("ADAPTER_RESILIENCE_DISABLED") == "1":
        return adapter
    policy = RetryPolicy(
        max_attempts=int(os.getenv("ADAPTER_MAX_ATTEMPTS", "3")),
        base_delay_ms=int(os.getenv("ADAPTER_BASE_DELAY_MS", "200")),
        max_delay_ms=int(os.getenv("ADAPTER_MAX_DELAY_MS", "2000")),
        timeout_ms=int(os.getenv("ADAPTER_TIMEOUT_MS", "5000")),
    )
    return ResilientAdapter(adapter, policy=policy)


class AdapterRegistry:
    """Lookup table for adapter instances."""

    def __init__(self, adapters: Dict[str, BaseAdapter]) -> None:
        self._adapters = dict(adapters)

    def get(self, name: str) -> BaseAdapter:
        if name not in self._adapters:
            available = ", ".join(sorted(self._adapters.keys()))
            raise ValueError(
                f'Adapter "{name}" not found. Available: [{available}]'
            )
        return self._adapters[name]

    def list_adapters(self) -> List[str]:
        return sorted(self._adapters.keys())


def create_default_registry() -> AdapterRegistry:
    """Factory: always registers mock; registers slack/feishu when env vars are set.

    All adapters are wrapped with ResilientAdapter so call sites get retry +
    timeout for free. Tests that want raw adapters can set
    ADAPTER_RESILIENCE_DISABLED=1 or build their own AdapterRegistry directly.
    """
    from core.adapters.feishu_adapter import FeishuAdapter
    from core.adapters.mock_adapter import MockAdapter
    from core.adapters.mock_reply_adapter import MockReplyAdapter
    from core.adapters.smtp_reply_adapter import SMTPReplyAdapter
    from core.adapters.slack_adapter import SlackAdapter

    adapters: Dict[str, BaseAdapter] = {}

    adapters["mock"] = _resilient(MockAdapter())
    reply_adapter = MockReplyAdapter()
    adapters[reply_adapter.name] = _resilient(reply_adapter)
    if SMTPReplyAdapter.is_configured_from_env():
        smtp_reply = SMTPReplyAdapter.from_env()
        adapters[smtp_reply.name] = _resilient(smtp_reply)

    slack_url = os.getenv("SLACK_WEBHOOK_URL")
    if slack_url:
        adapters["slack"] = _resilient(SlackAdapter(webhook_url=slack_url))

    feishu_url = os.getenv("FEISHU_WEBHOOK_URL")
    if feishu_url:
        adapters["feishu"] = _resilient(FeishuAdapter(webhook_url=feishu_url))

    requested_reply_adapter = get_reply_adapter_name()
    if requested_reply_adapter not in adapters:
        adapters["reply_mock"] = _resilient(MockReplyAdapter())

    return AdapterRegistry(adapters)
