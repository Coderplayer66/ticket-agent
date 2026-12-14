"""Adapter layer — new ABC-based framework."""
from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter
from core.adapters.feishu_adapter import FeishuAdapter
from core.adapters.mock_adapter import MockAdapter
from core.adapters.mock_reply_adapter import MockReplyAdapter
from core.adapters.registry import AdapterRegistry, create_default_registry
from core.adapters.smtp_reply_adapter import SMTPReplyAdapter
from core.adapters.slack_adapter import SlackAdapter

__all__ = [
    "BaseAdapter",
    "AdapterRequest",
    "AdapterResponse",
    "MockAdapter",
    "MockReplyAdapter",
    "SMTPReplyAdapter",
    "SlackAdapter",
    "FeishuAdapter",
    "AdapterRegistry",
    "create_default_registry",
]
