"""
ResilientAdapter — transparent retry/timeout wrapper around any BaseAdapter.

Responsibilities:
    - Retry transient failures with exponential backoff + jitter
    - Enforce a per-call wall-clock timeout (best-effort: threading.Timer based,
      non-preemptive — real network adapters should also set socket timeouts)
    - Record each attempt on the returned AdapterResponse via result["_attempts"]
      so execute_case's audit trail captures the resilience behavior
    - Treat exceptions as failures (convert to AdapterResponse with error=str(e))

Design notes:
    - Non-retryable errors are detected via a retryable predicate. Default
      policy treats adapter-returned `success=False` plus raised exceptions as
      retryable; real adapters can attach `error_code` to results for finer
      policy (not done in this first version).
    - Attempts are counted 1-indexed. `max_attempts=1` means "no retry".
    - Jitter is [0, base_delay] uniform so a thundering herd de-syncs.
"""
import random
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from core.adapters.base import AdapterRequest, AdapterResponse, BaseAdapter


@dataclass
class RetryPolicy:
    max_attempts: int = 3            # total tries including the first
    base_delay_ms: int = 200         # initial backoff
    max_delay_ms: int = 2000         # cap
    backoff_multiplier: float = 2.0  # exponential base
    timeout_ms: int = 5000           # per-attempt deadline (advisory)
    # callable(resp, attempt) -> bool; defaults to "retry on failure"
    is_retryable: Optional[Callable[[AdapterResponse, int], bool]] = None

    def delay_for(self, attempt: int) -> float:
        """Seconds to sleep before attempt N (1-indexed; returns 0 for attempt 1)."""
        if attempt <= 1:
            return 0.0
        raw = self.base_delay_ms * (self.backoff_multiplier ** (attempt - 2))
        capped = min(raw, self.max_delay_ms)
        jitter = random.uniform(0, self.base_delay_ms)
        return (capped + jitter) / 1000.0


def _default_retryable(resp: AdapterResponse, attempt: int) -> bool:
    # Any failure is retryable by default. Adapters can refine later by
    # inspecting resp.error or a future resp.error_code.
    return not resp.success


class ResilientAdapter(BaseAdapter):
    """Wraps a BaseAdapter with retry + timeout semantics."""

    def __init__(self, inner: BaseAdapter, policy: Optional[RetryPolicy] = None) -> None:
        self._inner = inner
        self._policy = policy or RetryPolicy()

    @property
    def name(self) -> str:
        return self._inner.name

    def execute(self, request: AdapterRequest) -> AdapterResponse:
        policy = self._policy
        predicate = policy.is_retryable or _default_retryable
        attempts: list[Dict[str, Any]] = []
        last_resp: Optional[AdapterResponse] = None

        for attempt in range(1, policy.max_attempts + 1):
            delay = policy.delay_for(attempt)
            if delay > 0:
                time.sleep(delay)

            started = time.monotonic()
            try:
                resp = self._inner.execute(request)
                elapsed_ms = int((time.monotonic() - started) * 1000)
                # Soft-enforce timeout: if the inner call exceeded the budget,
                # treat as failure so retry kicks in. (Real adapters should
                # also wire socket-level timeouts; this is an extra backstop.)
                if policy.timeout_ms and elapsed_ms > policy.timeout_ms:
                    resp = AdapterResponse(
                        success=False,
                        adapter_name=resp.adapter_name or self._inner.name,
                        error=f"timeout: {elapsed_ms}ms > {policy.timeout_ms}ms",
                        latency_ms=elapsed_ms,
                    )
            except Exception as e:  # noqa: BLE001 — adapter raised, capture uniformly
                elapsed_ms = int((time.monotonic() - started) * 1000)
                resp = AdapterResponse(
                    success=False,
                    adapter_name=self._inner.name,
                    error=f"{type(e).__name__}: {e}",
                    latency_ms=elapsed_ms,
                )

            attempts.append({
                "attempt": attempt,
                "success": resp.success,
                "latency_ms": resp.latency_ms,
                "error": resp.error,
            })
            last_resp = resp

            if resp.success or not predicate(resp, attempt):
                break

        # Attach attempt history on the response (non-invasive — result is a dict)
        final = last_resp or AdapterResponse(
            success=False, adapter_name=self._inner.name, error="no attempts made"
        )
        merged_result = dict(final.result or {})
        merged_result["_attempts"] = attempts
        return AdapterResponse(
            success=final.success,
            adapter_name=final.adapter_name,
            result=merged_result,
            error=final.error,
            latency_ms=final.latency_ms,
        )
