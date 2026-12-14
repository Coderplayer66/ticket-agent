"""Mock notification adapter. Swap for Slack/Feishu/Teams impl later."""
from typing import Any, Dict


_counter = 2000


class MockNotificationAdapter:
    name = "notify_team"

    def call(self, issue_type: str, ticket_id: str, **_: Any) -> Dict[str, Any]:
        global _counter
        _counter += 1
        notification_id = f"NOTIFY-{_counter}"
        return {
            "success": True,
            "notification_id": notification_id,
            "ticket_id": ticket_id,
            "channel": "internal",
            "message": f"内部通知 {notification_id} 已发送，关联工单 {ticket_id}",
        }
