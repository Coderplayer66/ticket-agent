"""
Tests for ResilientAdapter: retry on failure, stop on success, exception capture,
attempt history attached to the result.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter
from core.adapters.resilient import ResilientAdapter, RetryPolicy


class _FlakyAdapter(BaseAdapter):
    """Fails the first `fail_n` calls, then succeeds."""

    def __init__(self, fail_n: int):
        self._fail_n = fail_n
        self._calls = 0

    @property
    def name(self) -> str:
        return "flaky"

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        self._calls += 1
        if self._calls <= self._fail_n:
            return AdapterResponse(
                success=False, adapter_name="flaky",
                error=f"transient #{self._calls}", latency_ms=1,
            )
        return AdapterResponse(
            success=True, adapter_name="flaky",
            result={"ok": True}, latency_ms=1,
        )

    @property
    def calls(self) -> int:
        return self._calls


class _ExplodingAdapter(BaseAdapter):
    @property
    def name(self) -> str:
        return "exploding"

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        raise RuntimeError("boom")


_ZERO_DELAY = RetryPolicy(max_attempts=3, base_delay_ms=0, max_delay_ms=0, timeout_ms=0)


def test_retry_succeeds_after_two_failures():
    flaky = _FlakyAdapter(fail_n=2)
    wrapped = ResilientAdapter(flaky, _ZERO_DELAY)
    resp = wrapped.execute(AdapterRequest(action="x", case_id="c"))
    assert resp.success
    assert flaky.calls == 3
    assert len(resp.result["_attempts"]) == 3
    assert resp.result["_attempts"][-1]["success"] is True


def test_stops_after_max_attempts():
    flaky = _FlakyAdapter(fail_n=99)  # always fails
    wrapped = ResilientAdapter(flaky, _ZERO_DELAY)
    resp = wrapped.execute(AdapterRequest(action="x", case_id="c"))
    assert resp.success is False
    assert flaky.calls == 3
    assert len(resp.result["_attempts"]) == 3


def test_exception_is_captured_as_failure_and_retried():
    boom = _ExplodingAdapter()
    wrapped = ResilientAdapter(boom, _ZERO_DELAY)
    resp = wrapped.execute(AdapterRequest(action="x", case_id="c"))
    assert resp.success is False
    assert "RuntimeError" in (resp.error or "")
    assert len(resp.result["_attempts"]) == 3


def test_first_call_succeeds_no_retry():
    flaky = _FlakyAdapter(fail_n=0)
    wrapped = ResilientAdapter(flaky, _ZERO_DELAY)
    resp = wrapped.execute(AdapterRequest(action="x", case_id="c"))
    assert resp.success
    assert flaky.calls == 1
    assert len(resp.result["_attempts"]) == 1


def test_custom_retryable_predicate_short_circuits():
    flaky = _FlakyAdapter(fail_n=99)
    policy = RetryPolicy(
        max_attempts=5, base_delay_ms=0, max_delay_ms=0, timeout_ms=0,
        is_retryable=lambda resp, attempt: False,  # never retry
    )
    wrapped = ResilientAdapter(flaky, policy)
    resp = wrapped.execute(AdapterRequest(action="x", case_id="c"))
    assert resp.success is False
    assert flaky.calls == 1
