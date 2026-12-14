"""Simulated tool functions (no external systems are called)."""

_ticket_counter = 1000
_notification_counter = 2000


def create_ticket(issue_type: str, account_id: str, issue_summary: str) -> dict:
    """Simulate creating a ticket.

    Returns a dict containing ticket_id.
    """
    global _ticket_counter
    _ticket_counter += 1

    ticket_id = f"TICKET-{_ticket_counter}"

    return {
        "success": True,
        "ticket_id": ticket_id,
        "issue_type": issue_type,
        "account_id": account_id,
        "title": issue_summary[:30] + "..." if len(issue_summary) > 30 else issue_summary,
        "message": f"工单 {ticket_id} 已创建",
    }


def notify_team(issue_type: str, ticket_id: str) -> dict:
    """Simulate sending an internal notification.

    Returns a dict containing notification_id.
    """
    global _notification_counter
    _notification_counter += 1

    notification_id = f"NOTIFY-{_notification_counter}"

    return {
        "success": True,
        "notification_id": notification_id,
        "issue_type": issue_type,
        "ticket_id": ticket_id,
        "message": f"已通知相关团队处理工单 {ticket_id}",
    }
