import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "api"))

from system_profile import build_system_profile  # noqa: E402


def test_system_profile_defaults_to_assisted(monkeypatch):
    monkeypatch.delenv("AGENT_EXECUTION_MODE", raising=False)
    monkeypatch.delenv("LLM_ENABLED", raising=False)
    profile = build_system_profile()
    assert profile.execution_mode == "assisted"
    assert profile.auto_execute_enabled is False


def test_system_profile_autonomous_reflects_env(monkeypatch):
    monkeypatch.setenv("AGENT_EXECUTION_MODE", "autonomous")
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("LLM_MODE", "merge")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    profile = build_system_profile()
    assert profile.execution_mode == "autonomous"
    assert profile.auto_execute_enabled is True
    assert profile.llm_enabled is True
    assert profile.llm_mode == "merge"
    assert profile.llm_model == "gpt-4o-mini"
