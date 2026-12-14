"""Feishu (Lark) notification adapter using custom bot webhooks."""
import time
from typing import Any, Dict

import requests

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter


class FeishuAdapter(BaseAdapter):
    """Send text/card messages to a Feishu custom bot webhook."""

    def __init__(self, webhook_url: str) -> None:
        self.webhook_url = webhook_url

    @property
    def name(self) -> str:
        return "feishu"

    def _emoji_for(self, severity: str) -> str:
        mapping: Dict[str, str] = {
            "critical": "🔴",
            "high": "🟠",
            "medium": "🟡",
            "low": "🟢",
        }
        return mapping.get(severity.lower(), "⚪")

    def _build_text(self, request: AdapterRequest) -> str:
        payload = request.payload
        severity = payload.get("severity", "unknown")
        issue_type = payload.get("issue_type", "unknown")
        issue_summary = payload.get("issue_summary", "无摘要")
        account_id = payload.get("account_id", "")
        ticket_id = payload.get("ticket_id", "")
        emoji = self._emoji_for(severity)

        lines = [
            f"{emoji} **[{severity.upper()}]** 新工单通知",
            f"",
            f"**Case ID:** {request.case_id}",
            f"**Issue Type:** {issue_type}",
            f"**Severity:** {severity}",
        ]
        if account_id:
            lines.append(f"**Account ID:** {account_id}")
        if ticket_id:
            lines.append(f"**Ticket ID:** {ticket_id}")
        lines.extend([
            f"",
            f"**Summary:**\n{issue_summary}",
        ])
        return "\n".join(lines)

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        t0 = time.perf_counter()
        body: Dict[str, Any] = {
            "msg_type": "text",
            "content": {
                "text": self._build_text(request),
            },
        }

        try:
            resp = requests.post(
                self.webhook_url,
                json=body,
                timeout=5,
            )
            latency_ms = int((time.perf_counter() - t0) * 1000)

            try:
                resp_json = resp.json()
            except Exception:
                resp_json = {}

            if resp.status_code == 200 and resp_json.get("code") == 0:
                return AdapterResponse(
                    success=True,
                    adapter_name=self.name,
                    result={"feishu_status": "sent", "response": resp_json},
                    latency_ms=latency_ms,
                )

            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error=f"Feishu returned status={resp.status_code}, body={resp_json}",
                latency_ms=latency_ms,
            )

        except requests.Timeout:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error="Feishu request timed out after 5s",
                latency_ms=latency_ms,
            )
        except requests.RequestException as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error=f"Feishu request failed: {type(exc).__name__}: {exc}",
                latency_ms=latency_ms,
            )
