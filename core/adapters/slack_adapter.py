"""Slack notification adapter using Incoming Webhooks."""
import time
from typing import Any, Dict

import requests

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter


class SlackAdapter(BaseAdapter):
    """Send formatted Block Kit messages to a Slack Incoming Webhook."""

    def __init__(self, webhook_url: str) -> None:
        self.webhook_url = webhook_url

    @property
    def name(self) -> str:
        return "slack"

    def _emoji_for(self, severity: str) -> str:
        mapping: Dict[str, str] = {
            "critical": "🔴",
            "high": "🟠",
            "medium": "🟡",
            "low": "🟢",
        }
        return mapping.get(severity.lower(), "⚪")

    def _build_blocks(self, payload: Dict[str, Any]) -> list[Dict[str, Any]]:
        severity = payload.get("severity", "unknown")
        issue_type = payload.get("issue_type", "unknown")
        issue_summary = payload.get("issue_summary", "无摘要")
        action = payload.get("action", "执行")
        case_id = payload.get("case_id", "unknown")
        emoji = self._emoji_for(severity)

        return [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} [{severity.upper()}] 新工单需要处理",
                    "emoji": True,
                },
            },
            {"type": "divider"},
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Case ID:*\n{case_id}"},
                    {"type": "mrkdwn", "text": f"*Issue Type:*\n{issue_type}"},
                    {"type": "mrkdwn", "text": f"*Severity:*\n{severity}"},
                    {"type": "mrkdwn", "text": f"*Action:*\n{action}"},
                ],
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*Summary:*\n{issue_summary}"},
            },
            {"type": "divider"},
        ]

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        t0 = time.perf_counter()
        payload = request.payload

        blocks = self._build_blocks(payload)
        body: Dict[str, Any] = {
            "text": f"[{payload.get('severity', 'unknown').upper()}] 新工单 {request.case_id}",
            "blocks": blocks,
        }

        try:
            resp = requests.post(
                self.webhook_url,
                json=body,
                timeout=5,
            )
            latency_ms = int((time.perf_counter() - t0) * 1000)

            if resp.status_code == 200 and resp.text.strip() == "ok":
                return AdapterResponse(
                    success=True,
                    adapter_name=self.name,
                    result={"slack_status": "sent", "response": resp.text},
                    latency_ms=latency_ms,
                )

            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error=f"Slack returned status={resp.status_code}, body={resp.text}",
                latency_ms=latency_ms,
            )

        except requests.Timeout:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error="Slack request timed out after 5s",
                latency_ms=latency_ms,
            )
        except requests.RequestException as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return AdapterResponse(
                success=False,
                adapter_name=self.name,
                error=f"Slack request failed: {type(exc).__name__}: {exc}",
                latency_ms=latency_ms,
            )
