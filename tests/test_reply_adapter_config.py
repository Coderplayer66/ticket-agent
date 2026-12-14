import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.adapters.reply_config import get_reply_adapter_name


def test_reply_adapter_defaults_to_mock(monkeypatch):
    monkeypatch.delenv("REPLY_ADAPTER", raising=False)
    assert get_reply_adapter_name() == "reply_mock"


def test_reply_adapter_reads_env(monkeypatch):
    monkeypatch.setenv("REPLY_ADAPTER", "reply_mock")
    assert get_reply_adapter_name() == "reply_mock"
