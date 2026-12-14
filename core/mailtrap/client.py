from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

import requests

from core.config import MailtrapConfig
from core.gmail.body_cleaner import clean_email_body


class MailtrapError(Exception):
    pass


@dataclass(frozen=True)
class FetchedMailtrapEmail:
    message_id: str
    subject: str
    sender: str
    date: str
    body_text: str
    body_html: str


class MailtrapClient:
    """
    Mailtrap Email Sandbox API client.

    The messages listing path is inferred from Mailtrap's sandbox SDK shape:
    /api/accounts/{account_id}/inboxes/{inbox_id}/messages
    """

    def __init__(self, config: MailtrapConfig) -> None:
        self._config = config
        if not config.is_configured:
            raise MailtrapError("Mailtrap is not configured. Set MAILTRAP_API_TOKEN, MAILTRAP_ACCOUNT_ID, MAILTRAP_INBOX_ID.")

    @property
    def _headers(self) -> Dict[str, str]:
        return {
            "Api-Token": self._config.api_token,
            "Accept": "application/json",
        }

    def _get_message(self, message_id: str) -> Dict[str, Any]:
        """Fetch a single message with full fields including txt_path."""
        resp = requests.get(
            f"{self._config.base_url}/api/accounts/{self._config.account_id}"
            f"/inboxes/{self._config.inbox_id}/messages/{message_id}",
            headers=self._headers,
            timeout=15,
        )
        if resp.ok:
            return resp.json()
        return {}

    def list_messages(self, limit: int = 25) -> List[FetchedMailtrapEmail]:
        resp = requests.get(
            f"{self._config.base_url}/api/accounts/{self._config.account_id}/inboxes/{self._config.inbox_id}/messages",
            headers=self._headers,
            params={"page": 1, "items": limit},
            timeout=30,
        )
        if not resp.ok:
            raise MailtrapError(f"Mailtrap messages fetch failed: {resp.status_code} {resp.text}")
        data = resp.json()
        raw_messages = data if isinstance(data, list) else data.get("messages", data.get("items", []))
        # Fetch full message details (list endpoint omits body paths)
        result = []
        for item in raw_messages:
            msg_id = str(item.get("id", ""))
            if msg_id and (not item.get("text_body") and not item.get("txt_path")):
                full = self._get_message(msg_id)
                if full:
                    item = full
            result.append(self._parse_message(item))
        return result

    def probe(self) -> Dict[str, Any]:
        messages = self.list_messages(limit=1)
        sample_subject = messages[0].subject if messages else ""
        return {
            "ok": True,
            "sample_count": len(messages),
            "sample_subject": sample_subject,
        }

    def get_status(self) -> Dict[str, Any]:
        return {
            "configured": self._config.is_configured,
            "account_id": self._config.account_id,
            "inbox_id": self._config.inbox_id,
            "base_url": self._config.base_url,
            "api_token_present": bool(self._config.api_token),
        }

    def _fetch_body(self, path: str) -> str:
        """Fetch body content from a Mailtrap message part path."""
        if not path:
            return ""
        url = f"{self._config.base_url}{path}"
        try:
            resp = requests.get(url, headers=self._headers, timeout=15)
            if resp.ok:
                return resp.text
        except Exception:
            pass
        return ""

    def _parse_message(self, item: Dict[str, Any]) -> FetchedMailtrapEmail:
        sender = ""
        from_info = item.get("from_email") or item.get("from") or {}
        if isinstance(from_info, dict):
            sender = from_info.get("email") or from_info.get("address") or ""
        elif isinstance(from_info, str):
            sender = from_info

        # Mailtrap list endpoint omits body content — fetch via txt_path / html_path
        text_body = item.get("text_body") or item.get("text") or ""
        html_body = item.get("html_body") or item.get("html") or ""

        if not text_body and item.get("txt_path"):
            text_body = self._fetch_body(item["txt_path"])
        if not html_body and item.get("html_path"):
            html_body = self._fetch_body(item["html_path"])
        if not text_body and html_body:
            text_body = clean_email_body(html_body)

        received = item.get("created_at") or item.get("sent_at") or item.get("updated_at") or ""

        return FetchedMailtrapEmail(
            message_id=str(item.get("id", "")),
            subject=str(item.get("subject", "")),
            sender=sender,
            date=str(received),
            body_text=clean_email_body(text_body),
            body_html=str(html_body),
        )
