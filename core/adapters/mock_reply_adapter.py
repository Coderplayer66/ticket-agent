"""Mock customer reply adapter for local development and tests."""

import time

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter


class MockReplyAdapter(BaseAdapter):
    @property
    def name(self) -> str:
        return "reply_mock"

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        t0 = time.perf_counter()
        result = {
            "reply_id": f"REPLY-{int(time.time())}",
            "subject": request.payload.get("subject", ""),
            "mode": request.payload.get("mode", "draft_for_human"),
            "mock": True,
        }
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return AdapterResponse(
            success=True,
            adapter_name=self.name,
            result=result,
            latency_ms=latency_ms,
        )
