"""
Configuration module.
Reads from environment variables (loaded via python-dotenv in main.py).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional


class ConfigError(Exception):
    """Raised when a required configuration value is missing or invalid."""


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    enabled: bool = False
    mode: str = "shadow"

    def __post_init__(self) -> None:
        if not self.api_key or self.api_key.startswith("your-"):
            raise ConfigError(
                "LLM_API_KEY is required. Set it in .env (see .env.example)."
            )
        valid_modes = {"shadow", "merge", "off", "llm_only"}
        if self.mode not in valid_modes:
            raise ConfigError(f"LLM_MODE must be one of {valid_modes}, got {self.mode}")


@dataclass(frozen=True)
class AdapterConfig:
    feishu_webhook_url: Optional[str] = None
    notification_adapter: str = "mock"
    reply_adapter: str = "reply_mock"


@dataclass(frozen=True)
class IMAPConfig:
    host: str = "outlook.office365.com"
    port: int = 993
    user: str = ""
    password: str = ""
    folder: str = "INBOX"
    poll_interval: int = 300
    max_fetch: int = 10

    def __post_init__(self) -> None:
        if self.port not in {993, 143}:
            raise ConfigError(f"IMAP port must be 993 or 143, got {self.port}")


@dataclass(frozen=True)
class MailtrapConfig:
    api_token: str = ""
    account_id: str = ""
    inbox_id: str = ""
    base_url: str = "https://mailtrap.io"

    @property
    def is_configured(self) -> bool:
        return bool(
            self.api_token
            and not self.api_token.startswith("your-")
            and self.account_id
            and not self.account_id.startswith("your-")
            and self.inbox_id
            and not self.inbox_id.startswith("your-")
        )


@dataclass(frozen=True)
class RedisConfig:
    url: str = "redis://localhost:6379"


@dataclass(frozen=True)
class AppConfig:
    llm: LLMConfig
    adapter: AdapterConfig
    imap: IMAPConfig
    mailtrap: MailtrapConfig
    redis: RedisConfig
    internal_api_url: str = "http://localhost:8000"


def load_config(environ: Optional[dict[str, str]] = None) -> AppConfig:
    env = environ or os.environ

    def _get(key: str, default: str = "") -> str:
        return env.get(key, default).strip()

    def _bool(key: str, default: bool = False) -> bool:
        return env.get(key, str(default)).lower() in {"1", "true", "yes"}

    def _int(key: str, default: int = 0) -> int:
        try:
            return int(env.get(key, str(default)))
        except ValueError as exc:
            raise ConfigError(f"{key} must be an integer") from exc

    llm = LLMConfig(
        api_key=_get("LLM_API_KEY"),
        base_url=_get("LLM_BASE_URL", "https://api.deepseek.com/v1"),
        model=_get("LLM_MODEL", "deepseek-chat"),
        enabled=_bool("LLM_ENABLED", False),
        mode=_get("LLM_MODE", "shadow"),
    )

    adapter = AdapterConfig(
        feishu_webhook_url=_get("FEISHU_WEBHOOK_URL") or None,
        notification_adapter=_get("NOTIFICATION_ADAPTER", "mock"),
        reply_adapter=_get("REPLY_ADAPTER", "reply_mock"),
    )

    imap = IMAPConfig(
        host=_get("EMAIL_HOST", "outlook.office365.com"),
        port=_int("EMAIL_PORT", 993),
        user=_get("EMAIL_USER"),
        password=_get("EMAIL_PASSWORD"),
        folder=_get("EMAIL_FOLDER", "INBOX"),
        poll_interval=_int("EMAIL_POLL_INTERVAL", 300),
        max_fetch=_int("EMAIL_MAX_FETCH", 10),
    )

    mailtrap = MailtrapConfig(
        api_token=_get("MAILTRAP_API_TOKEN"),
        account_id=_get("MAILTRAP_ACCOUNT_ID"),
        inbox_id=_get("MAILTRAP_INBOX_ID"),
        base_url=_get("MAILTRAP_BASE_URL", "https://mailtrap.io"),
    )

    redis = RedisConfig(url=_get("REDIS_URL", "redis://localhost:6379"))

    return AppConfig(
        llm=llm,
        adapter=adapter,
        imap=imap,
        mailtrap=mailtrap,
        redis=redis,
        internal_api_url=_get("INTERNAL_API_URL", "http://localhost:8000"),
    )


_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    global _config
    if _config is None:
        _config = load_config()
    return _config


def reset_config() -> None:
    global _config
    _config = None
