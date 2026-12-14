"""Reply adapter selection helpers."""

from __future__ import annotations

import os

from api.runtime_settings import get_runtime_setting


def get_reply_adapter_name() -> str:
    raw = get_runtime_setting("reply_adapter", "REPLY_ADAPTER", "reply_mock")
    return raw or "reply_mock"
