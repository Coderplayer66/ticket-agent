"""
LLMConfig — production-grade configuration for the LLM extraction pipeline.

All values are read from environment variables (with ``.env`` support via
``python-dotenv``).  Changing any variable takes effect on the next service
restart; no code changes required.

Emergency brake::

    LLM_ENABLED=false python -m uvicorn main:app --reload

When ``enabled=false`` the pipeline silently skips every LLM call and all
field sources remain ``"rule"``.
"""
import os


class LLMConfig:
    """Immutable-ish configuration object for LLM extraction."""

    def __init__(self):
        self.enabled: bool = os.getenv("LLM_ENABLED", "false").lower() == "true"
        self.mode: str = os.getenv("LLM_MODE", "merge")          # off | shadow | merge
        self.model: str = os.getenv("LLM_MODEL", "deepseek-chat")
        self.api_key: str = os.getenv("LLM_API_KEY", "")
        self.base_url: str | None = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1") or None
        self.max_retries: int = int(os.getenv("LLM_MAX_RETRIES", "2"))
        self.timeout: float = float(os.getenv("LLM_TIMEOUT", "30.0"))
        self.reply_timeout: float = float(os.getenv("LLM_REPLY_TIMEOUT", str(self.timeout)))
        self.prompt_version: str = os.getenv("LLM_PROMPT_VERSION", "v1")

    def to_dict(self) -> dict:
        """Serialize for audit logs / health checks (hides API key)."""
        return {
            "enabled": self.enabled,
            "mode": self.mode,
            "model": self.model,
            "base_url": self.base_url,
            "max_retries": self.max_retries,
            "timeout": self.timeout,
            "reply_timeout": self.reply_timeout,
            "prompt_version": self.prompt_version,
            "api_key_present": bool(self.api_key),
        }
