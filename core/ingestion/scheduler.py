"""Scheduler — orchestrates the email ingestion pipeline via Redis queue."""

import asyncio
import base64
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from apscheduler.schedulers.blocking import BlockingScheduler

from core.config import MailtrapConfig
from core.extraction.pdf_extractor import extract_text_from_pdf_bytes
from core.gmail.prefilter import is_complaint_email, get_match_reason
from core.mailtrap.client import MailtrapClient, MailtrapError
from core.ingestion.dedup import is_processed, make_email_hash
from core.ingestion.email_poller import EmailPoller
from core.queue.worker import get_redis_pool, enqueue_email
from core.state.case_state import Attachment

_NOW_FMT = "%Y-%m-%d %H:%M:%S"


def _ts() -> str:
    return datetime.now().strftime(_NOW_FMT)


def _build_attachments(parsed_email: Dict) -> List[Attachment]:
    """Convert raw email attachments into CaseState Attachment models."""
    attachments: List[Attachment] = []
    for att in parsed_email.get("attachments", []):
        filename = att.get("filename", "")
        content_type = att.get("content_type", "application/octet-stream")
        data = att.get("data", b"")
        is_pdf = content_type == "application/pdf" or filename.lower().endswith(".pdf")
        extracted_text = (
            extract_text_from_pdf_bytes(data, filename) if is_pdf else ""
        )
        attachments.append(
            Attachment(
                filename=filename,
                content_type=content_type,
                size_bytes=len(data),
                storage_ref="",
                extracted_text=extracted_text,
            )
        )
    return attachments


async def run_ingestion_cycle() -> Dict[str, int]:
    """
    Run one full email ingestion → enqueue cycle.
    Emails are pushed into the Redis queue for async worker processing.

    Returns summary dict:
        {"fetched": int, "processed": int, "skipped": int, "failed": int}
    """
    print(f"[{_ts()}] 开始检查新邮件...")

    fetched = 0
    processed = 0
    skipped = 0
    failed = 0

    redis_pool = None
    try:
        redis_pool = await get_redis_pool()
    except Exception as e:
        print(f"[{_ts()}] Redis 连接失败，本次不入队: {e}")
        return {"fetched": 0, "processed": 0, "skipped": 0, "failed": 0}

    try:
        emails = _fetch_candidate_emails()
    except Exception as e:
        print(f"[{_ts()}] 拉取邮件失败: {e}")
        return {"fetched": 0, "processed": 0, "skipped": 0, "failed": 0}

    fetched = len(emails)
    print(f"[{_ts()}] 发现 {fetched} 封新邮件")

    for em in emails:
        subject = em.get("subject", "")
        sender = em.get("sender", "")
        date_str = em.get("date_str", "")
        body_text = em.get("body_text", "")

        email_hash = make_email_hash(sender, subject, date_str)

        if is_processed(email_hash):
            print(f"  [跳过] {subject}（已处理过）")
            skipped += 1
            continue

        print(f"  [处理] {subject} | 发件人: {sender}")

        try:
            job_id = await enqueue_email(
                redis_pool=redis_pool,
                email_text=body_text,
                subject=subject,
                sender=sender,
                date_str=date_str,
                email_hash=email_hash,
                attachments_data=em.get("attachments", []),
            )
            print(f"  → 已入队，job_id: {job_id}")
            processed += 1

        except Exception as e:
            print(f"  [错误] 入队失败: {e}")
            traceback.print_exc()
            failed += 1
            continue

    if redis_pool is not None:
        await redis_pool.close()

    print(f"[{_ts()}] 本次完成 — 处理:{processed} 跳过:{skipped} 失败:{failed}")
    return {
        "fetched": fetched,
        "processed": processed,
        "skipped": skipped,
        "failed": failed,
    }


def _fetch_candidate_emails() -> List[Dict]:
    mailtrap_emails = _fetch_mailtrap_emails()
    if mailtrap_emails:
        return mailtrap_emails
    return EmailPoller().fetch_new_emails()


def _fetch_mailtrap_emails() -> List[Dict]:
    config = MailtrapConfig(
        api_token=os.getenv("MAILTRAP_API_TOKEN", "").strip(),
        account_id=os.getenv("MAILTRAP_ACCOUNT_ID", "").strip(),
        inbox_id=os.getenv("MAILTRAP_INBOX_ID", "").strip(),
        base_url=os.getenv("MAILTRAP_BASE_URL", "https://mailtrap.io").strip(),
    )
    if not config.is_configured:
        return []
    try:
        fetched = MailtrapClient(config).list_messages(limit=int(os.getenv("EMAIL_MAX_FETCH", "10")))
    except MailtrapError:
        return []

    candidate_emails: List[Dict] = []
    for item in fetched:
        if not is_complaint_email(item.subject, item.body_text):
            continue
        candidate_emails.append(
            {
                "subject": item.subject,
                "sender": item.sender,
                "date_str": item.date,
                "body_text": item.body_text,
                "attachments": [],
                "mailtrap_id": item.message_id,
                "thread_id": "",
                "match_reason": get_match_reason(item.subject, item.body_text),
            }
        )
    return candidate_emails


def start_scheduler() -> None:
    """Start the blocking scheduler that runs ingestion cycles periodically."""
    interval = int(os.getenv("EMAIL_POLL_INTERVAL", "300"))
    scheduler = BlockingScheduler()
    scheduler.add_job(
        lambda: asyncio.get_event_loop().run_until_complete(run_ingestion_cycle()),
        "interval",
        seconds=interval,
        next_run_time=datetime.now(),
    )
    print(f"邮件轮询已启动，每 {interval} 秒检查一次")
    print(f"邮箱: {os.getenv('EMAIL_USER', '未配置')}")
    scheduler.start()
