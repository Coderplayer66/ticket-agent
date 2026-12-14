"""
SQLite persistence layer for CaseState and audit events.

- cases table stores serialized CaseState (JSON).
- events table stores structured audit events keyed by run_id.

All writes use WAL mode and explicit connection closing.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from email.utils import parseaddr
from typing import Any, Dict, List, Optional

_DB_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "data"
)
DB_PATH = os.path.join(_DB_DIR, "database.db")
os.makedirs(_DB_DIR, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init_db() -> None:
    """Idempotent schema creation. Call once at startup."""
    conn = get_connection()
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS cases (
                run_id      TEXT PRIMARY KEY,
                state_json  TEXT NOT NULL,
                created_at  TEXT NOT NULL,
                updated_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id      TEXT NOT NULL,
                event_type  TEXT NOT NULL,
                status      TEXT NOT NULL,
                message     TEXT NOT NULL,
                payload     TEXT NOT NULL,
                ts          TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_events_run_id
                ON events(run_id);

            CREATE TABLE IF NOT EXISTS email_dedup (
                email_hash   TEXT PRIMARY KEY,
                case_id      TEXT NOT NULL,
                sender       TEXT NOT NULL DEFAULT '',
                subject      TEXT NOT NULL DEFAULT '',
                processed_at TEXT NOT NULL,
                FOREIGN KEY (case_id) REFERENCES cases(run_id)
            );

            CREATE INDEX IF NOT EXISTS idx_email_dedup_hash
                ON email_dedup(email_hash);
        """)
        conn.commit()
        print(f"[DB] 初始化完成: {DB_PATH}")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# CaseState
# ---------------------------------------------------------------------------

def save_case_state(state_dict: dict) -> None:
    """Upsert a CaseState dict into the cases table."""
    run_id = state_dict["run_id"]
    now = datetime.now().isoformat()
    created_at = state_dict.get("created_at") or now
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO cases (run_id, state_json, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET
                state_json = excluded.state_json,
                updated_at = excluded.updated_at
            """,
            (run_id, json.dumps(state_dict, ensure_ascii=False, default=str), created_at, now),
        )
        conn.commit()
    finally:
        conn.close()


def load_case_state(run_id: str) -> Optional[dict]:
    """Load a CaseState dict by run_id. Returns None if not found."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT state_json FROM cases WHERE run_id = ?", (run_id,)
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["state_json"])
    finally:
        conn.close()


def list_case_states(limit: int = 50, offset: int = 0) -> List[dict]:
    """List case summaries ordered by updated_at DESC."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT
                c.run_id,
                c.state_json,
                c.created_at,
                c.updated_at,
                COALESCE(
                    (
                        SELECT ed.sender
                        FROM email_dedup ed
                        WHERE ed.case_id = c.run_id
                        ORDER BY ed.processed_at DESC
                        LIMIT 1
                    ),
                    ''
                ) AS sender,
                COALESCE(
                    (
                        SELECT ed.subject
                        FROM email_dedup ed
                        WHERE ed.case_id = c.run_id
                        ORDER BY ed.processed_at DESC
                        LIMIT 1
                    ),
                    json_extract(c.state_json, '$.original_input.subject'),
                    ''
                ) AS subject
            FROM cases c
            ORDER BY updated_at DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
        result = []
        for row in rows:
            d = json.loads(row["state_json"])
            result.append({
                "run_id": row["run_id"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "path": d.get("decision", {}).get("path", ""),
                "issue_type": d.get("extracted_fields", {}).get("issue_type", ""),
                "severity": d.get("extracted_fields", {}).get("severity", ""),
                "account_id": d.get("extracted_fields", {}).get("account_id", ""),
                "subject": row["subject"] or d.get("original_input", {}).get("subject", ""),
                "sender": row["sender"] or "",
                "email_text": d.get("original_input", {}).get("email_text", ""),
                "execution_status": d.get("execution_state", {}).get("status", ""),
                "approval_status": d.get("approval_state", {}).get("status", ""),
                "has_reply_draft": bool(d.get("reply_draft", {}).get("enabled")),
            })
        return result
    finally:
        conn.close()


def case_exists(run_id: str) -> bool:
    """Check whether a run_id exists in the cases table."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT 1 FROM cases WHERE run_id = ?", (run_id,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def save_event(
    run_id: str,
    event_type: str,
    status: str,
    message: str,
    payload: dict,
    ts: str,
) -> None:
    """Append a single audit event to the events table."""
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO events (run_id, event_type, status, message, payload, ts)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                event_type,
                status,
                message,
                json.dumps(payload, ensure_ascii=False, default=str),
                ts,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def load_events(run_id: str) -> List[dict]:
    """Load all events for a run_id ordered by id ASC."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT event_type, status, message, payload, ts
            FROM events
            WHERE run_id = ?
            ORDER BY id ASC
            """,
            (run_id,),
        ).fetchall()
        return [
            {
                "stage": r["event_type"],
                "status": r["status"],
                "message": r["message"],
                "data": json.loads(r["payload"]),
                "timestamp": r["ts"],
            }
            for r in rows
        ]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

def get_stats() -> dict:
    """Return database statistics."""
    conn = get_connection()
    try:
        total_cases = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        total_events = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        by_path = conn.execute(
            "SELECT json_extract(state_json, '$.decision.path') as path, COUNT(*) as count FROM cases GROUP BY path"
        ).fetchall()
        return {
            "total_cases": total_cases,
            "total_events": total_events,
            "by_path": {r["path"] or "unknown": r["count"] for r in by_path},
            "db_path": DB_PATH,
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Email deduplication
# ---------------------------------------------------------------------------

def is_email_processed(email_hash: str) -> bool:
    """检查邮件是否已处理（查数据库）"""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT 1 FROM email_dedup WHERE email_hash = ?",
            (email_hash,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def mark_email_processed(
    email_hash: str,
    case_id: str,
    sender: str = "",
    subject: str = "",
) -> None:
    """
    记录邮件已处理。
    用 INSERT OR IGNORE 保证并发安全：两个请求同时到达时只有一条记录被写入。
    """
    conn = get_connection()
    try:
        with conn:
            conn.execute("""
                INSERT OR IGNORE INTO email_dedup
                    (email_hash, case_id, sender, subject, processed_at)
                VALUES (?, ?, ?, ?, ?)
            """, (
                email_hash,
                case_id,
                sender,
                subject,
                datetime.now(timezone.utc).isoformat(),
            ))
    finally:
        conn.close()


def get_case_id_by_hash(email_hash: str) -> Optional[str]:
    """根据 email_hash 找到已处理的 case_id，找不到返回 None"""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT case_id FROM email_dedup WHERE email_hash = ?",
            (email_hash,)
        ).fetchone()
        return row["case_id"] if row else None
    finally:
        conn.close()


def get_case_sender(case_id: str) -> str:
    """Return the latest recorded sender email for a case, if available."""
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT sender
            FROM email_dedup
            WHERE case_id = ?
            ORDER BY processed_at DESC
            LIMIT 1
            """,
            (case_id,),
        ).fetchone()
        sender = row["sender"] if row and row["sender"] else ""
        return parseaddr(sender)[1] or sender
    finally:
        conn.close()
