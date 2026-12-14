"""
System profile helpers.

This module centralizes the agent's operating posture so the API, worker, and
UI can all talk about the same concepts:
    - execution_mode: what level of autonomy the agent is allowed to use
    - llm posture: whether the LLM is advisory, merged, disabled, etc.
    - safety posture: whether auto execution is constrained to low-risk paths
"""

from __future__ import annotations

import os
from typing import Any, Dict, Literal

from pydantic import BaseModel

from runtime_settings import get_runtime_setting


ExecutionMode = Literal["dry_run", "assisted", "autonomous"]


class SystemProfile(BaseModel):
    execution_mode: ExecutionMode
    auto_execute_enabled: bool
    require_human_for_high_risk: bool
    llm_enabled: bool
    llm_mode: str
    llm_model: str
    notification_adapter: str
    reply_adapter: str
    planner_style: Literal["predictable", "adaptive"] = "adaptive"
    summary: str


def get_execution_mode() -> ExecutionMode:
    raw = get_runtime_setting("execution_mode", "AGENT_EXECUTION_MODE", "assisted").lower()
    if raw in {"dry_run", "assisted", "autonomous"}:
        return raw  # type: ignore[return-value]
    return "assisted"


def build_system_profile() -> SystemProfile:
    execution_mode = get_execution_mode()
    auto_execute_enabled = execution_mode == "autonomous"
    require_human_for_high_risk = True
    llm_enabled = os.getenv("LLM_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
    llm_mode = os.getenv("LLM_MODE", "shadow").strip() or "shadow"
    llm_model = os.getenv("LLM_MODEL", "deepseek-chat").strip() or "deepseek-chat"
    notification_adapter = get_runtime_setting("notification_adapter", "NOTIFICATION_ADAPTER", "mock")
    reply_adapter = get_runtime_setting("reply_adapter", "REPLY_ADAPTER", "reply_mock")

    if execution_mode == "dry_run":
        summary = "Agent only analyzes and simulates plans. No outbound execution is allowed."
    elif execution_mode == "autonomous":
        summary = "Agent can auto-execute low-risk cases and escalates high-risk or ambiguous cases to humans."
    else:
        summary = "Agent analyzes every case and prepares execution plans, but humans decide when to run them."

    return SystemProfile(
        execution_mode=execution_mode,
        auto_execute_enabled=auto_execute_enabled,
        require_human_for_high_risk=require_human_for_high_risk,
        llm_enabled=llm_enabled,
        llm_mode=llm_mode,
        llm_model=llm_model,
        notification_adapter=notification_adapter,
        reply_adapter=reply_adapter,
        planner_style="adaptive",
        summary=summary,
    )


def execution_policy_snapshot() -> Dict[str, Any]:
    profile = build_system_profile()
    return {
        "execution_mode": profile.execution_mode,
        "auto_execute_enabled": profile.auto_execute_enabled,
        "require_human_for_high_risk": profile.require_human_for_high_risk,
        "planner_style": profile.planner_style,
        "reply_adapter": profile.reply_adapter,
    }
