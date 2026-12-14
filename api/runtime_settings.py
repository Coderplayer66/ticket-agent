"""
Runtime settings persistence.

Stores operator-controlled settings in a local JSON file so the front-end
settings page can update actual system behavior without editing env vars.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict


SETTINGS_PATH = Path(__file__).resolve().parent.parent / "data" / "runtime_settings.json"

DEFAULTS: Dict[str, Any] = {
    "execution_mode": "",
    "notification_adapter": "",
    "reply_adapter": "",
    "mailtrap_last_sync_summary": "",
}


def _ensure_parent() -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)


def load_runtime_settings() -> Dict[str, Any]:
    _ensure_parent()
    if not SETTINGS_PATH.exists():
        return dict(DEFAULTS)
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return dict(DEFAULTS)
    if not isinstance(data, dict):
        return dict(DEFAULTS)
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in data.items() if k in DEFAULTS})
    return merged


def save_runtime_settings(updates: Dict[str, Any]) -> Dict[str, Any]:
    current = load_runtime_settings()
    for key in DEFAULTS:
        if key in updates:
            if isinstance(updates[key], str):
                current[key] = updates[key].strip()
            else:
                current[key] = updates[key]
    _ensure_parent()
    SETTINGS_PATH.write_text(
        json.dumps(current, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return current


def get_runtime_setting(name: str, env_key: str, default: str) -> str:
    settings = load_runtime_settings()
    value = str(settings.get(name, "")).strip()
    if value:
        return value
    return os.getenv(env_key, default).strip() or default
