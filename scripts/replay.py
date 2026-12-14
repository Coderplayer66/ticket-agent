"""
Replay a CaseState from an event stream.

Event-sourcing rehearsal. Given the structured `data` payloads attached to the
canonical events, we can reconstruct every field of CaseState except timestamps
(which are captured at event time, not state time).

This script is a manual-run tool, not a runtime dependency. It proves the audit
log is rich enough to serve as a source of truth in a future persistent store.

Usage:
    # 1. Run the API, produce a case, grab run_id
    #    curl -s -X POST localhost:8000/analyze -H 'content-type: application/json' \\
    #         -d '{"email_text":"..."}'  → RUN-xxx
    # 2. Exercise it (approve, execute) as needed.
    # 3. Pull logs:  curl -s localhost:8000/logs/RUN-xxx > events.json
    # 4. Replay:     python scripts/replay.py events.json
    #                → prints reconstructed CaseState JSON

    # Or call replay_from_events() in-process against an audit_log stream:
    from audit_log import get_logs
    from scripts.replay import replay_from_events
    reconstructed = replay_from_events(get_logs(run_id), run_id=run_id)
"""
import json
import sys
from pathlib import Path
from typing import List

# Make core.* importable whether we run from project root or elsewhere.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.state.case_state import (
    ApprovalState,
    CaseState,
    Decision,
    ExecutionState,
    ExtractedFields,
    OriginalInput,
)


def replay_from_events(events: List[dict], run_id: str) -> CaseState:
    """
    Fold a list of audit events into a CaseState.

    Only the structured `data` payloads drive the fold — human-readable `message`
    fields are ignored. Events the replay doesn't understand are skipped (so new
    event kinds can be added without breaking replay).

    Post-condition: the returned CaseState matches the live snapshot in case_store
    up to timestamps (which are captured at event time, not transition time).
    """
    email_text = ""
    extracted: ExtractedFields = ExtractedFields()
    decision: Decision = Decision()
    approval: ApprovalState = ApprovalState()
    execution: ExecutionState = ExecutionState()

    for ev in events:
        stage = ev.get("stage")
        data = ev.get("data") or {}

        if stage == "case_created":
            email_text = data.get("email_text", "")

        elif stage == "extraction_completed":
            ef = data.get("extracted_fields")
            if ef:
                extracted = ExtractedFields.model_validate(ef)

        elif stage == "decision_made":
            d = data.get("decision")
            if d:
                decision = Decision.model_validate(d)

        elif stage == "approval_overrides_applied":
            ef = data.get("extracted_fields")
            if ef:
                extracted = ExtractedFields.model_validate(ef)

        elif stage == "approval_completed":
            # This event carries the authoritative post-approval snapshot.
            if "approval_state" in data:
                approval = ApprovalState.model_validate(data["approval_state"])
            if "decision" in data:
                decision = Decision.model_validate(data["decision"])
            if "extracted_fields" in data:
                extracted = ExtractedFields.model_validate(data["extracted_fields"])

        elif stage == "execution_completed":
            es = data.get("execution_state")
            if es:
                execution = ExecutionState.model_validate(es)

        # adapter_called / execution_requested / execution_validated etc. are
        # informational for replay purposes — execution_completed carries the
        # final ExecutionState with adapter_calls already attached.

    return CaseState(
        run_id=run_id,
        original_input=OriginalInput(email_text=email_text),
        extracted_fields=extracted,
        decision=decision,
        approval_state=approval,
        execution_state=execution,
    )


def _cli() -> int:
    if len(sys.argv) < 2:
        print("usage: python scripts/replay.py <events.json>", file=sys.stderr)
        print("  events.json is the body returned by GET /logs/{run_id}", file=sys.stderr)
        return 2

    with open(sys.argv[1], "r", encoding="utf-8") as f:
        payload = json.load(f)

    # Accept either the raw /logs response {run_id, count, events} or a bare events list.
    if isinstance(payload, dict) and "events" in payload:
        events = payload["events"]
        run_id = payload.get("run_id", "REPLAY")
    else:
        events = payload
        run_id = "REPLAY"

    state = replay_from_events(events, run_id=run_id)
    print(json.dumps(state.model_dump(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())
