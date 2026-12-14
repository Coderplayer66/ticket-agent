"""Mock ticket adapter. Swap for Jira/Linear/ZenDesk impl later without touching endpoint code."""
from typing import Any, Dict


_counter = 1000


class MockTicketAdapter:
    name = "create_ticket"

    def call(self, issue_type: str, account_id: str, issue_summary: str, **_: Any) -> Dict[str, Any]:
        global _counter
        _counter += 1
        ticket_id = f"TICKET-{_counter}"
        return {
            "success": True,
            "ticket_id": ticket_id,
            "issue_type": issue_type,
            "account_id": account_id,
            "title": issue_summary[:30] + "..." if len(issue_summary) > 30 else issue_summary,
            "message": f"工单 {ticket_id} 已创建",
        }
