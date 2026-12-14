"""
Audit log — structured event store keyed by run_id.

Each event carries:
  - stage   : canonical stage name (case_created, decision_made, adapter_called, …)
  - status  : success | blocked | failed | skipped | requires_review
  - message : human-readable summary
  - data    : structured payload; for key stages this is rich enough to replay
              CaseState from an event stream (see scripts/replay.py)
  - timestamp
"""
import time
from collections import OrderedDict
from typing import Any, Dict, List, Optional

from core.storage.database import save_event


# LRU cap — unbounded growth was a memory leak under long-running ingestion.
# Cold reads fall back to SQLite via load_events().
_AUDIT_CACHE_MAX = 1024
_audit_cache: "OrderedDict[str, List[dict]]" = OrderedDict()


def log_event(
    run_id: str,
    stage: str,
    status: str,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
) -> None:
    ts = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
    event = {
        "stage": stage,
        "status": status,
        "message": message,
        "data": data or {},
        "timestamp": ts,
    }

    # In-memory cache (for hot reads) — LRU bounded
    bucket = _audit_cache.get(run_id)
    if bucket is None:
        bucket = []
        _audit_cache[run_id] = bucket
        if len(_audit_cache) > _AUDIT_CACHE_MAX:
            _audit_cache.popitem(last=False)
    else:
        _audit_cache.move_to_end(run_id)
    bucket.append(event)

    # Persist to SQLite
    save_event(
        run_id=run_id,
        event_type=stage,
        status=status,
        message=message,
        payload=data or {},
        ts=ts,
    )


def get_logs(run_id: str) -> List[dict]:
    """Return logs from in-memory cache (fast) or fall back to DB."""
    if run_id in _audit_cache:
        return _audit_cache[run_id]
    # cold read from DB
    from core.storage.database import load_events
    return load_events(run_id)


def reset_audit() -> None:
    """Test helper."""
    _audit_cache.clear()


def generate_run_id(prefix: str = "RUN") -> str:
    """UUID4 suffix — collision-free under concurrent ingestion."""
    import uuid
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


if __name__ == "__main__":
    rid = generate_run_id()
    log_event(rid, "case_created", "success", "test", data={"email_text": "hello"})
    print(rid, get_logs(rid))
