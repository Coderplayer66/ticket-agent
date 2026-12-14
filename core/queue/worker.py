"""Redis connection helpers and queue management for the arq task queue."""

import base64
import os
from typing import Optional

from arq import create_pool
from arq.connections import RedisSettings


def get_redis_settings() -> RedisSettings:
    """Parse RedisSettings from REDIS_URL environment variable."""
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    url = redis_url.replace("redis://", "").replace("rediss://", "")
    if "@" in url:
        url = url.split("@", 1)[1]
    if ":" in url:
        host, port_str = url.split(":", 1)
        port = int(port_str.split("/")[0])
    else:
        host = url.split("/")[0]
        port = 6379
    return RedisSettings(host=host, port=port)


async def get_redis_pool():
    """Create and return a Redis connection pool for enqueuing tasks."""
    return await create_pool(get_redis_settings())


async def enqueue_email(
    redis_pool,
    email_text: str,
    subject: str,
    sender: str,
    date_str: str,
    email_hash: str,
    attachments_data: Optional[list] = None,
) -> str:
    """
    Enqueue a single email processing task.

    Uses ``email_hash`` as ``_job_id`` so arq deduplicates identical emails
    automatically. Returns the job_id (which equals email_hash).
    """
    from core.queue.tasks import process_email_task

    safe_attachments = []
    for att in (attachments_data or []):
        safe_attachments.append({
            "filename": att.get("filename", ""),
            "content_type": att.get("content_type", ""),
            "data_b64": base64.b64encode(att.get("data", b"")).decode("utf-8"),
        })

    job = await redis_pool.enqueue_job(
        "process_email_task",
        email_text=email_text,
        subject=subject,
        sender=sender,
        date_str=date_str,
        email_hash=email_hash,
        attachments_data=safe_attachments,
        _job_id=email_hash,
    )

    if job is None:
        print(f"[Queue] 任务已在队列中，跳过重复入队: {subject}")
        return email_hash

    print(f"[Queue] 任务已入队: {subject} | job_id={job.job_id}")
    return job.job_id


async def get_job_status(redis_pool, job_id: str) -> dict:
    """Query the status of a previously enqueued job."""
    from arq.jobs import Job
    job = Job(job_id, redis_pool)
    try:
        status = await job.status()
        info = await job.info()
        return {
            "job_id": job_id,
            "status": status.value if status else "unknown",
            "result": info.result if info else None,
            "enqueue_time": (
                info.enqueue_time.isoformat()
                if info and info.enqueue_time else None
            ),
            "start_time": (
                info.start_time.isoformat()
                if info and info.start_time else None
            ),
            "finish_time": (
                info.finish_time.isoformat()
                if info and info.finish_time else None
            ),
        }
    except Exception as e:
        return {"job_id": job_id, "status": "unknown", "error": str(e)}


async def get_queue_health(redis_pool) -> dict:
    """Return a health snapshot for the Redis queue."""
    try:
        pong = await redis_pool.ping()
        queue_len = await redis_pool.zcard("arq:queue")
        return {
            "redis": "ok" if pong else "error",
            "queue_length": queue_len or 0,
            "redis_url": os.getenv("REDIS_URL", "redis://localhost:6379"),
        }
    except Exception as e:
        return {"redis": "error", "error": str(e), "queue_length": 0}
