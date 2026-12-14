"""
Adapter base layer — ABC + dataclass contract.

Every outbound action (create ticket, notify team, Slack, Jira, etc.) goes through
a BaseAdapter implementation. invoke() wraps the call in timing + error capture
and returns an AdapterCall record suitable for ExecutionState.adapter_calls and
the audit log.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class AdapterRequest:
    """Uniform input for any adapter execution."""

    action: str
    case_id: str
    payload: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AdapterResponse:
    """Uniform output from any adapter execution."""

    success: bool
    adapter_name: str
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    latency_ms: Optional[int] = None


class BaseAdapter(ABC):
    """Abstract base for all outbound adapters."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable adapter identifier."""
        ...

    @abstractmethod
    def execute(self, request: AdapterRequest) -> AdapterResponse:
        """Execute the adapter action and return a uniform response."""
        ...
