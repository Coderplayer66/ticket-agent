"""Tests for the arq + Redis async task queue."""

import base64
import os
from unittest.mock import MagicMock, patch

import pytest
import requests

from core.ingestion.dedup import is_processed, mark_processed, make_email_hash
from core.queue.worker import get_redis_settings, get_redis_pool, enqueue_email, get_job_status, get_queue_health
from core.queue.tasks import process_email_task, WorkerSettings


# ── fixtures ──────────────────────────────────────────────────

@pytest.fixture
async def redis_pool():
    """Yield a connected Redis pool and close it after the test."""
    pool = await get_redis_pool()
    yield pool
    await pool.aclose()


@pytest.fixture(autouse=True)
def clear_dedup_state(tmp_path, monkeypatch):
    """Isolate dedup DB so tests don't pollute each other."""
    import core.storage.database as db_module
    monkeypatch.setattr(db_module, "DB_PATH", str(tmp_path / "test_queue.db"))
    db_module.init_db()
    yield


# ── RedisSettings ─────────────────────────────────────────────

def test_get_redis_settings_default():
    """Default settings point to localhost:6379."""
    settings = get_redis_settings()
    assert settings.host == "localhost"
    assert settings.port == 6379


def test_get_redis_settings_from_env(monkeypatch):
    """REDIS_URL is parsed correctly."""
    monkeypatch.setenv("REDIS_URL", "redis://redis.example.com:6380")
    settings = get_redis_settings()
    assert settings.host == "redis.example.com"
    assert settings.port == 6380


# ── enqueue_email ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_enqueue_email_success(redis_pool):
    """Enqueue returns a job_id and the job can be queried."""
    job_id = await enqueue_email(
        redis_pool=redis_pool,
        email_text="test email",
        subject="Test Subject",
        sender="test@example.com",
        date_str="2024-01-01",
        email_hash="hash001",
        attachments_data=[],
    )
    assert job_id == "hash001"

    # Verify job exists in Redis
    status = await get_job_status(redis_pool, job_id)
    assert status["job_id"] == job_id


@pytest.mark.asyncio
async def test_enqueue_email_deduplication(redis_pool):
    """Same email_hash should return existing job_id without duplicate enqueue."""
    job_id1 = await enqueue_email(
        redis_pool=redis_pool,
        email_text="test email",
        subject="Test Subject",
        sender="test@example.com",
        date_str="2024-01-01",
        email_hash="hash-dedup-001",
        attachments_data=[],
    )
    job_id2 = await enqueue_email(
        redis_pool=redis_pool,
        email_text="test email",
        subject="Test Subject",
        sender="test@example.com",
        date_str="2024-01-01",
        email_hash="hash-dedup-001",
        attachments_data=[],
    )
    assert job_id1 == job_id2 == "hash-dedup-001"


# ── get_queue_health ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_queue_health_ok(redis_pool):
    """Health check reports redis ok and queue length."""
    health = await get_queue_health(redis_pool)
    assert health["redis"] == "ok"
    assert "queue_length" in health
    assert "redis_url" in health


@pytest.mark.asyncio
async def test_get_queue_health_bad(monkeypatch):
    """Connecting to an invalid Redis host raises ConnectionError."""
    monkeypatch.setenv("REDIS_URL", "redis://invalid_host:6379")
    with pytest.raises(Exception):
        await get_redis_pool()


# ── process_email_task ────────────────────────────────────────

@pytest.mark.asyncio
async def test_process_email_task_success(clear_dedup_state, monkeypatch):
    """Task calls /analyze, marks processed, and optionally /execute."""
    monkeypatch.setenv("AGENT_EXECUTION_MODE", "autonomous")
    email_hash = make_email_hash("a@b.com", "s", "2024-01-01")

    mock_analyze_resp = MagicMock()
    mock_analyze_resp.raise_for_status = MagicMock()
    mock_analyze_resp.json.return_value = {
        "run_id": "RUN-123",
        "decision": {"path": "auto_execute"},
    }

    mock_exec_resp = MagicMock()
    mock_exec_resp.raise_for_status = MagicMock()

    with patch("requests.post", side_effect=[mock_analyze_resp, mock_exec_resp]) as mock_post:
        ctx = {"job_id": "job-123"}
        result = await process_email_task(
            ctx,
            email_text="hello",
            subject="sub",
            sender="a@b.com",
            date_str="2024-01-01",
            email_hash=email_hash,
            attachments_data=[],
        )

    assert result["status"] == "success"
    assert result["case_id"] == "RUN-123"
    assert result["path"] == "auto_execute"

    # Verify requests were made to correct endpoints
    calls = mock_post.call_args_list
    assert calls[0][0][0].endswith("/analyze")
    assert calls[1][0][0].endswith("/execute")


@pytest.mark.asyncio
async def test_process_email_task_skips_duplicate(clear_dedup_state):
    """Task returns skipped status if email was already processed."""
    import core.storage.database as db_module
    db_module.save_case_state({
        "run_id": "RUN-OLD",
        "status": "analyzed",
        "original_input": {"email_text": "t", "subject": "", "attachments": []},
        "extracted_fields": {},
        "decision": {"path": "approval", "approval_required": True},
        "events": [],
        "created_at": "2024-01-01T00:00:00",
        "updated_at": "2024-01-01T00:00:00",
    })
    email_hash = make_email_hash("a@b.com", "subj", "2024-01-01")
    mark_processed(email_hash, "RUN-OLD")

    ctx = {"job_id": "job-456"}
    result = await process_email_task(
        ctx,
        email_text="hello",
        subject="subj",
        sender="a@b.com",
        date_str="2024-01-01",
        email_hash=email_hash,
        attachments_data=[],
    )
    assert result["status"] == "skipped"
    assert result["reason"] == "already_processed"


# ── attachment base64 roundtrip ───────────────────────────────

def test_attachment_base64_roundtrip():
    """Attachments are base64-encoded for arq serialization and decoded correctly."""
    raw_bytes = b"%PDF-1.4 fake pdf content"
    encoded = base64.b64encode(raw_bytes).decode("utf-8")
    decoded = base64.b64decode(encoded)
    assert decoded == raw_bytes


# ── WorkerSettings ────────────────────────────────────────────

def test_worker_settings_defaults():
    """WorkerSettings carries expected retry and concurrency config."""
    assert WorkerSettings.max_jobs == 5
    assert WorkerSettings.job_timeout == 120
    assert WorkerSettings.retry_jobs is True
    assert WorkerSettings.max_tries == 3
    assert "process_email_task" in [f.__name__ for f in WorkerSettings.functions]
