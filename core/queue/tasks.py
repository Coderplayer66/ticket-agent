"""arq task definitions — executed by worker processes."""

import base64
import os

from arq.connections import RedisSettings

from api.runtime_settings import get_runtime_setting


def _execution_mode() -> str:
    raw = get_runtime_setting("execution_mode", "AGENT_EXECUTION_MODE", "assisted").lower()
    if raw in {"dry_run", "assisted", "autonomous"}:
        return raw
    return "assisted"


async def process_email_task(
    ctx: dict,
    email_text: str,
    subject: str,
    sender: str,
    date_str: str,
    email_hash: str,
    attachments_data: list,
) -> dict:
    """
    Asynchronously process one email end-to-end.
    Runs inside the worker process, not the main process.
    attachments_data format: [{filename, content_type, data_b64}]
    """
    from core.ingestion.dedup import is_processed
    from core.extraction.pdf_extractor import extract_text_from_pdf_bytes
    from core.state.case_state import Attachment

    task_id = ctx.get("job_id", "unknown")
    print(f"[Worker] 开始处理 {task_id}: {subject}")

    # Deduplication guard (in case the task was enqueued twice)
    if is_processed(email_hash):
        print(f"[Worker] 跳过重复邮件: {subject}")
        return {"status": "skipped", "reason": "already_processed"}

    # Rebuild Attachment list from base64
    attachments = []
    for att in (attachments_data or []):
        raw_bytes = base64.b64decode(att["data_b64"])
        extracted_text = ""
        if (
            att["content_type"] == "application/pdf"
            or att["filename"].lower().endswith(".pdf")
        ):
            extracted_text = extract_text_from_pdf_bytes(raw_bytes, att["filename"])
        attachments.append(
            Attachment(
                filename=att["filename"],
                content_type=att["content_type"],
                size_bytes=len(raw_bytes),
                storage_ref="",
                extracted_text=extracted_text,
            )
        )

    # ── Call analyze via HTTP (avoids circular imports) ──
    try:
        import requests

        api_url = os.getenv("INTERNAL_API_URL", "http://localhost:8000")

        resp = requests.post(
            f"{api_url}/analyze",
            data={
                "email_text": email_text,
                "subject": subject,
                "email_hash": email_hash,
            },
            timeout=60,
        )
        resp.raise_for_status()
        case_state = resp.json()
        case_id = case_state["run_id"]
        decision_path = case_state.get("decision", {}).get("path", "unknown")

        # If idempotent return, analyze already did mark_email_processed
        if case_state.get("_idempotent"):
            print(f"[Worker] 幂等返回，复用已有 case: {case_id}")
            return {"status": "idempotent", "case_id": case_id, "path": decision_path}

        # Normal return: mark_processed already done inside /analyze endpoint
        print(f"[Worker] 完成: case_id={case_id}, path={decision_path}")

        if decision_path == "auto_execute" and _execution_mode() == "autonomous":
            exec_resp = requests.post(
                f"{api_url}/execute",
                json={"run_id": case_id},
                timeout=60,
            )
            exec_resp.raise_for_status()
            print(f"[Worker] 已自动执行: case_id={case_id}")

        return {
            "status": "success",
            "case_id": case_id,
            "path": decision_path,
        }

    except Exception as e:
        print(f"[Worker] 处理失败: {subject}, 错误: {e}")
        raise  # Must raise so arq triggers retry


class WorkerSettings:
    redis_settings = None  # set dynamically in start_worker.py
    functions = [process_email_task]
    max_jobs = 5
    job_timeout = 120
    retry_jobs = True
    max_tries = 3
    health_check_interval = 60
