"""Mock adapter for local development and tests — no real outbound calls."""
import time
from typing import Any, Dict

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter


class MockAdapter(BaseAdapter):
    """Fake adapter that prints to stdout and always succeeds."""

    @property
    def name(self) -> str:
        return "mock"

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        t0 = time.perf_counter()
        print(
            f"[MOCK] execute: action={request.action}, case_id={request.case_id}, "
            f"payload={request.payload}"
        )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        result: dict = {"mock": True, "action": request.action}
        if request.action == "create_ticket":
            result["ticket_id"] = f"TICKET-{int(time.time())}"
        elif request.action == "notify_team":
            result["notification_id"] = f"NOTIFY-{int(time.time())}"
        elif request.action == "send_customer_reply":
            result["reply_id"] = f"REPLY-{int(time.time())}"
        return AdapterResponse(
            success=True,
            adapter_name=self.name,
            result=result,
            latency_ms=latency_ms,
        )
