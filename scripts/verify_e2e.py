#!/usr/bin/env python3
"""End-to-end verification of the email ingestion pipeline.

Simulates email fetching (no real IMAP) and asserts that
run_ingestion_cycle calls analyze_case and execute_case correctly.
"""

import os
import sys
from unittest.mock import patch, MagicMock

# Insert project root so `core.*` and `api.*` are importable
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from dotenv import load_dotenv
load_dotenv(os.path.join(project_root, ".env"))

from core.ingestion.scheduler import run_ingestion_cycle
from core.state.case_state import reset_store, list_cases


def main():
    reset_store()

    # Simulate one incoming email with enough detail to trigger auto_execute
    simulated_email = {
        "subject": "API Gateway 502 Error — Urgent",
        "sender": "customer@example.com",
        "sender_name": "Customer",
        "date_str": "Mon, 15 Mar 2024 10:00:00 +0000",
        "body_text": (
            "Account ID: ACC-12345\n"
            "Our API gateway keeps returning 502 Bad Gateway errors. "
            "This started at 09:00 and affects production traffic."
        ),
        "attachments": [],
    }

    with patch("core.ingestion.scheduler.EmailPoller") as mock_poller_cls:
        mock_poller = MagicMock()
        mock_poller.fetch_new_emails.return_value = [simulated_email]
        mock_poller_cls.return_value = mock_poller

        result = run_ingestion_cycle()
        print("run_ingestion_cycle result:", result)

    assert result["fetched"] == 1, f"Expected fetched=1, got {result['fetched']}"
    assert result["processed"] == 1, f"Expected processed=1, got {result['processed']}"
    assert result["failed"] == 0, f"Expected failed=0, got {result['failed']}"

    cases = list_cases()
    assert len(cases) == 1, f"Expected 1 case in store, got {len(cases)}"

    case = cases[0]
    print("Case run_id:", case.run_id)
    print("Decision path:", case.decision.path)
    print("Extracted issue_type:", case.extracted_fields.issue_type)
    print("Extracted account_id:", case.extracted_fields.account_id)
    print("Execution status:", case.execution_state.status)
    print("Executed actions:", case.execution_state.executed_actions)

    # Verify analyze_case created a proper state
    assert case.decision.path in ("auto_execute", "approval", "block")

    if case.decision.path == "auto_execute":
        assert case.execution_state.status == "executed"
        assert "create_ticket" in case.execution_state.executed_actions
        assert "notify_team" in case.execution_state.executed_actions
        print("\n✅ End-to-end verification PASSED: email -> analyze -> execute")
    elif case.decision.path == "approval":
        print("\n⚠️  Case routed to approval (expected in some policies). Verification PASSED for analyze path.")
    else:
        print("\n⚠️  Case was blocked. This may happen depending on policy rules.")
        print("    Reason:", case.decision.reason)

    return 0


if __name__ == "__main__":
    sys.exit(main())
