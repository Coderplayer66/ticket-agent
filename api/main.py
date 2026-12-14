"""
TicketAgent API.

Every endpoint is a CaseState transition:
    load_case → mutate → save_case → emit structured events → return CaseState

Events are canonical (case_created, extraction_completed, decision_made,
approval_*, execution_*, adapter_*) and carry enough structured `data` to
reconstruct a CaseState from the event stream (see scripts/replay.py).
"""
import os
import sys
import time
import base64
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List

# Make `core.*` importable when uvicorn is launched from api/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Load .env so os.getenv sees LLM_API_KEY / LLM_ENABLED / LLM_MODEL etc.
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from case_service import analyze_case, analyze_case_with_compat, execute_case
from reply_regenerator import regenerate_reply_draft, template_fallback_draft
from core.config import MailtrapConfig
from core.mailtrap.client import MailtrapClient, MailtrapError
from core.storage.database import init_db, get_stats, get_case_sender
from core.ingestion.scheduler import run_ingestion_cycle
from core.queue.worker import get_redis_pool, get_job_status, get_queue_health
from system_profile import build_system_profile
from runtime_settings import load_runtime_settings, save_runtime_settings
from core.adapters.smtp_reply_adapter import SMTPReplyAdapter

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from audit_log import generate_run_id, get_logs, log_event
from decision import (
    classify_issue_type,
    classify_severity,
    compute_missing_fields,
    decide,
    extract_identity,
    infer_rule_sources,
    product_area_for,
)
from kb_retriever import retrieve_rules
from core.extraction.pdf_extractor import extract_text_from_pdf_bytes

# Importing the package wires the mock adapters into the registry.
from core.adapters.registry import create_default_registry
from core.adapters.base import AdapterRequest
from core.state.case_state import (
    AdapterCall,
    ApprovalState,
    Attachment,
    CaseState,
    Decision,
    ExecutionState,
    ExtractedFields,
    OriginalInput,
    list_cases,
    load_case,
    save_case,
)


_redis_pool = None


def _cors_origins() -> list[str]:
    raw = os.getenv("CORS_ALLOW_ORIGINS", "").strip()
    if raw:
        return [origin.strip() for origin in raw.split(",") if origin.strip()]
    return [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    global _redis_pool
    init_db()
    _redis_pool = await get_redis_pool()
    try:
        yield
    finally:
        if _redis_pool is not None:
            await _redis_pool.close()
            _redis_pool = None


app = FastAPI(lifespan=_lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ========== extraction service ==========
# Single shared instance owned by case_service — do not re-instantiate here.
from case_service import extraction_service  # noqa: E402


# ========== request shapes ==========

class AnalyzeRequest(BaseModel):
    email_text: str
    subject: str = ""
    attachments: list = []
    email_hash: str = ""           # 新增，幂等用，可不传
    attachment_text_override: str = ""  # 新增，eval 测试附件场景用


_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff", ".heic"}
_IMAGE_CONTENT_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/tiff"}


def _is_image(content_type: str, filename: str) -> bool:
    import os
    ext = os.path.splitext(filename.lower())[1]
    return content_type in _IMAGE_CONTENT_TYPES or ext in _IMAGE_EXTENSIONS


MAX_ATTACHMENTS = 5
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB per file


async def _parse_attachments(files: List[UploadFile]) -> List[Attachment]:
    """Read uploaded files with strict count/size caps. Extract text from PDFs; annotate images."""
    if len(files) > MAX_ATTACHMENTS:
        raise HTTPException(
            status_code=400,
            detail=f"Too many attachments (max {MAX_ATTACHMENTS}).",
        )
    attachments: List[Attachment] = []
    for file in files:
        if not file.filename:
            continue
        file_bytes = await file.read(MAX_ATTACHMENT_BYTES + 1)
        if len(file_bytes) > MAX_ATTACHMENT_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Attachment '{file.filename}' exceeds 10 MB limit.",
            )
        ct = file.content_type or "application/octet-stream"
        is_pdf = ct == "application/pdf" or file.filename.lower().endswith(".pdf")
        is_img = _is_image(ct, file.filename)
        size_kb = round(len(file_bytes) / 1024, 1)

        if is_pdf:
            extracted_text = extract_text_from_pdf_bytes(file_bytes, file.filename)
            if not extracted_text:
                extracted_text = f"[PDF附件：{file.filename}（{size_kb}KB）— 未能提取文字内容，需人工查看]"
        elif is_img:
            # No OCR/vision available; annotate so LLM and routing know an image is present
            extracted_text = (
                f"[图片附件：{file.filename}（{size_kb}KB，类型：{ct}）"
                f"— 系统无法自动读取图片内容，已标记为需人工查看]"
            )
        else:
            extracted_text = f"[附件：{file.filename}（{size_kb}KB，类型：{ct}）— 不支持自动提取]"

        attachments.append(
            Attachment(
                filename=file.filename,
                content_type=ct,
                size_bytes=len(file_bytes),
                storage_ref="",
                extracted_text=extracted_text,
            )
        )
    return attachments


class ApproveRequest(BaseModel):
    run_id: str
    approved: bool
    account_id: str = ""
    customer_name: str = ""
    review_note: str = ""


class ExecuteRequest(BaseModel):
    run_id: str


class UpdateSystemSettingsRequest(BaseModel):
    execution_mode: str
    notification_adapter: str
    reply_adapter: str


class RegenerateReplyRequest(BaseModel):
    prompt: str = ""


class SaveReplyDraftRequest(BaseModel):
    subject: str = ""
    body: str = ""
    prompt: str = ""


class SendReplyRequest(BaseModel):
    subject: str = ""
    body: str = ""


def _mailtrap_client() -> MailtrapClient:
    config = MailtrapConfig(
        api_token=os.getenv("MAILTRAP_API_TOKEN", "").strip(),
        account_id=os.getenv("MAILTRAP_ACCOUNT_ID", "").strip(),
        inbox_id=os.getenv("MAILTRAP_INBOX_ID", "").strip(),
        base_url=os.getenv("MAILTRAP_BASE_URL", "https://mailtrap.io").strip(),
    )
    try:
        return MailtrapClient(config)
    except MailtrapError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _smtp_status() -> dict:
    return SMTPReplyAdapter.env_status()


def _reply_recipient(state: CaseState) -> str:
    extracted_email = (state.extracted_fields.email or "").strip()
    if extracted_email:
        return extracted_email
    return get_case_sender(state.run_id).strip()


# ========== health ==========

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/mailtrap/status")
def get_mailtrap_status():
    settings = load_runtime_settings()
    configured = False
    base_status = {
        "configured": False,
        "account_id": os.getenv("MAILTRAP_ACCOUNT_ID", "").strip(),
        "inbox_id": os.getenv("MAILTRAP_INBOX_ID", "").strip(),
        "base_url": os.getenv("MAILTRAP_BASE_URL", "https://mailtrap.io").strip(),
        "api_token_present": bool(os.getenv("MAILTRAP_API_TOKEN", "").strip()),
    }
    try:
        client = _mailtrap_client()
        base_status.update(client.get_status())
        configured = True
    except HTTPException:
        configured = False

    return {
        **base_status,
        "configured": configured,
        "last_sync_summary": settings.get("mailtrap_last_sync_summary", ""),
    }


@app.post("/mailtrap/test")
def test_mailtrap_connection():
    client = _mailtrap_client()
    try:
        result = client.probe()
    except MailtrapError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {
        "connected": True,
        **result,
    }


@app.get("/smtp/status")
def get_smtp_status():
    return {
        **_smtp_status(),
        "reply_adapter_selected": build_system_profile().reply_adapter == "smtp_reply",
    }


@app.post("/smtp/test")
def test_smtp_connection():
    if not SMTPReplyAdapter.is_configured_from_env():
        raise HTTPException(
            status_code=400,
            detail="SMTP is not configured. Set SMTP_* or MAILTRAP_SMTP_* first.",
        )
    adapter = SMTPReplyAdapter.from_env()
    ok, message = adapter.test_connection()
    if not ok:
        raise HTTPException(status_code=502, detail=message)
    return {
        "ok": True,
        "message": message,
        "adapter": adapter.name,
    }


@app.post("/mailtrap/sync")
async def sync_mailtrap_inbox():
    client = _mailtrap_client()
    summary = []
    redis_pool = None
    queue_available = True
    try:
        redis_pool = await get_redis_pool()
    except Exception:
        queue_available = False
    fetched = client.list_messages(limit=int(os.getenv("EMAIL_MAX_FETCH", "10")))
    complaint_count = 0
    enqueued = 0
    analyzed = 0
    skipped = 0
    for item in fetched:
        from core.gmail.prefilter import is_complaint_email
        from core.ingestion.dedup import make_email_hash
        from core.queue.worker import enqueue_email
        from core.storage.database import is_email_processed, mark_email_processed

        if is_complaint_email(item.subject, item.body_text):
            complaint_count += 1
            email_hash = make_email_hash(item.sender, item.subject, item.date)
            if is_email_processed(email_hash):
                skipped += 1
                continue

            if queue_available and redis_pool is not None:
                await enqueue_email(
                    redis_pool=redis_pool,
                    email_text=item.body_text,
                    subject=item.subject,
                    sender=item.sender,
                    date_str=item.date,
                    email_hash=email_hash,
                    attachments_data=[],
                )
                enqueued += 1
            else:
                payload = analyze_case_with_compat(
                    email_text=item.body_text,
                    subject=item.subject,
                    attachments=[],
                )
                mark_email_processed(
                    email_hash=email_hash,
                    case_id=payload.get("run_id", ""),
                    sender=item.sender,
                    subject=item.subject,
                )
                analyzed += 1
    summary.append(
        {
            "inbox_id": os.getenv("MAILTRAP_INBOX_ID", "").strip(),
            "fetched": len(fetched),
            "complaints": complaint_count,
            "enqueued": enqueued,
            "analyzed": analyzed,
            "skipped": skipped,
            "queue_available": queue_available,
        }
    )
    if redis_pool is not None:
        await redis_pool.close()
    save_runtime_settings(
        {
            "mailtrap_last_sync_summary": " | ".join(
                f"inbox {item['inbox_id']}: fetched {item['fetched']}, complaints {item['complaints']}, enqueued {item['enqueued']}, analyzed {item['analyzed']}, skipped {item['skipped']}"
                for item in summary
            )
        }
    )
    return {"accounts": summary, "count": len(summary)}


@app.get("/system-profile")
def get_system_profile():
    """Return the current agent operating profile."""
    return build_system_profile().model_dump()


@app.put("/system-profile")
def update_system_profile(req: UpdateSystemSettingsRequest):
    valid_execution_modes = {"dry_run", "assisted", "autonomous"}
    valid_notification_adapters = {"mock", "slack", "feishu"}
    valid_reply_adapters = {"reply_mock", "smtp_reply"}

    if req.execution_mode not in valid_execution_modes:
        raise HTTPException(status_code=400, detail="Invalid execution_mode")
    if req.notification_adapter not in valid_notification_adapters:
        raise HTTPException(status_code=400, detail="Invalid notification_adapter")
    if req.reply_adapter not in valid_reply_adapters:
        raise HTTPException(status_code=400, detail="Invalid reply_adapter")
    if req.reply_adapter == "smtp_reply" and not SMTPReplyAdapter.is_configured_from_env():
        raise HTTPException(
            status_code=400,
            detail="SMTP reply adapter is not configured. Set SMTP_* or MAILTRAP_SMTP_* before enabling smtp_reply.",
        )

    save_runtime_settings(
        {
            "execution_mode": req.execution_mode,
            "notification_adapter": req.notification_adapter,
            "reply_adapter": req.reply_adapter,
        }
    )
    return build_system_profile().model_dump()


# ========== /analyze ==========

def _flatten_compat(state: CaseState) -> dict:
    """
    Build a response dict that carries the full CaseState *and* flat top-level
    mirrors of the pre-refactor fields. The compat layer is scoped to /analyze
    because older integrations and demo scripts read these flat keys.
    Prefer reading from `state.*` in new code.
    """
    f = state.extracted_fields
    d = state.decision
    payload = state.model_dump()
    payload.update({
        "issue_type": f.issue_type,
        "severity": f.severity,
        "product_area": f.product_area,
        "issue_summary": f.issue_summary,
        "evidence_summary": f.evidence_summary,
        "account_id": f.account_id,
        "customer_name": f.customer_name,
        "missing_fields": list(f.missing_fields),
        "path": d.path,
        "reason": d.reason,
        "recommended_action": d.recommended_action,
        "risk_level": d.risk_level,
        "approval_required": d.approval_required,
        "should_auto_execute": d.should_auto_execute,
        "matched_rules": list(d.matched_rules),
        "llm_advice": d.llm_advice,
        "llm_path_reasoning": d.llm_path_reasoning,
        "action_plan": d.action_plan.model_dump() if d.action_plan else None,
        "blockers": [b.model_dump() for b in d.blockers],
        "reply_draft": state.reply_draft.model_dump(),
        "approval_deadline": state.approval_state.deadline_at,
        "approval_sla_minutes": state.approval_state.sla_minutes,
    })
    return payload


from field_builder import build_extracted_fields as _build_extracted_fields  # noqa: E402


@app.post("/analyze")
async def analyze(
    request: Request,
    email_text: str = Form(""),
    subject: str = Form(""),
    files: List[UploadFile] = File(default=[]),
    email_hash: str = Form(""),
    attachment_text_override: str = Form(""),
) -> dict:
    if not email_text and request.headers.get("content-type", "").startswith("application/json"):
        payload = await request.json()
        email_text = (payload or {}).get("email_text", "")
        subject = (payload or {}).get("subject", subject)
        email_hash = (payload or {}).get("email_hash", email_hash)
        attachment_text_override = (payload or {}).get(
            "attachment_text_override",
            attachment_text_override,
        )

    if not email_text:
        raise HTTPException(status_code=422, detail="email_text is required")

    # ---- idempotency guard (before any expensive work) ----
    if email_hash:
        from core.storage.database import is_email_processed, get_case_id_by_hash
        if is_email_processed(email_hash):
            existing_case_id = get_case_id_by_hash(email_hash)
            existing_case = load_case(existing_case_id) if existing_case_id else None
            if existing_case:
                print(f"[幂等] 邮件已处理，返回已有 case: {existing_case_id}")
                payload = _flatten_compat(existing_case)
                payload["_idempotent"] = True
                return payload

    # ---- attachment handling (override for eval, normal PDF path otherwise) ----
    if attachment_text_override:
        attachments = [
            Attachment(
                filename="override.txt",
                content_type="text/plain",
                size_bytes=len(attachment_text_override.encode()),
                storage_ref="",
                extracted_text=attachment_text_override,
            )
        ]
    else:
        attachments = await _parse_attachments(files)

    import asyncio, functools
    loop = asyncio.get_event_loop()
    payload = await loop.run_in_executor(
        None,
        functools.partial(
            analyze_case_with_compat,
            email_text=email_text,
            subject=subject,
            attachments=attachments,
        ),
    )

    # Include raw extraction envelopes for the front-end comparison view.
    # (extraction_service.extract is already called inside analyze_case; we use cached raw here)
    raw_rule = payload.pop("_raw_rule_extraction", {})
    raw_llm = payload.pop("_raw_llm_extraction", {})
    extracted = {}
    payload["_raw_rule_extraction"] = raw_rule
    payload["_raw_llm_extraction"] = raw_llm

    # ---- mark processed (atomic, safe for concurrent requests) ----
    if email_hash:
        from core.storage.database import mark_email_processed
        mark_email_processed(
            email_hash=email_hash,
            case_id=payload.get("run_id", ""),
            sender="",
            subject=subject,
        )

    return payload


# ========== /approve ==========

def _require_state(run_id: str) -> CaseState:
    state = load_case(run_id)
    if state is None:
        raise HTTPException(status_code=404, detail=f"run_id={run_id} not found")
    return state


@app.post("/approve", response_model=CaseState)
def approve(req: ApproveRequest) -> CaseState:
    state = _require_state(req.run_id)

    log_event(
        req.run_id,
        "approval_requested",
        "success",
        f"original_path={state.decision.path}, approved={req.approved}",
        data={
            "approved": req.approved,
            "account_id": req.account_id,
            "customer_name": req.customer_name,
            "review_note": req.review_note,
            "original_path": state.decision.path,
        },
    )

    # ----- rejection branch -----
    if not req.approved:
        state.approval_state = ApprovalState(
            status="rejected",
            review_note=req.review_note,
            decided_at=_now(),
        )
        prior_advice = state.decision.llm_advice
        resolved_advice = None
        if prior_advice is not None:
            resolved_advice = dict(prior_advice)
            resolved_advice["forced_approval"] = False
            resolved_advice["resolved_by"] = "human_override"
        state.decision = Decision(
            path="block",
            recommended_action="none",
            risk_level="高",
            reason=f"人工拒绝执行{('：' + req.review_note) if req.review_note else ''}",
            approval_required=False,
            should_auto_execute=False,
            decision_rules=["path_decision: 人工拒绝 -> block"],
            matched_rules=list(state.extracted_fields.classification_rules)
            + ["path_decision: 人工拒绝 -> block"],
            llm_advice=resolved_advice,
        )
        save_case(state)
        log_event(
            req.run_id,
            "approval_completed",
            "blocked",
            f"人工拒绝：{req.review_note}",
            data={
                "approval_state": state.approval_state.model_dump(),
                "decision": state.decision.model_dump(),
                "extracted_fields": state.extracted_fields.model_dump(),
            },
        )
        return state

    # ----- approval branch: merge overrides -----
    overrides: dict = {}
    if req.account_id:
        state.extracted_fields.account_id = req.account_id
        state.extracted_fields.field_sources["account_id"] = "human_override"
        overrides["account_id"] = req.account_id
    if req.customer_name:
        state.extracted_fields.customer_name = req.customer_name
        state.extracted_fields.field_sources["customer_name"] = "human_override"
        overrides["customer_name"] = req.customer_name

    state.extracted_fields.missing_fields = compute_missing_fields(
        state.extracted_fields, state.original_input.email_text
    )

    if overrides:
        log_event(
            req.run_id,
            "approval_overrides_applied",
            "success",
            f"overrides={overrides}",
            data={
                "overrides": overrides,
                "extracted_fields": state.extracted_fields.model_dump(),
            },
        )

    # ----- re-run decision with patched fields -----
    # Human override is authoritative — the operator has already seen the LLM/rule
    # divergence at analyze time and is now breaking the tie. Carry the original
    # advice forward for audit, but annotate it as human-resolved so downstream
    # consumers know the divergence is no longer load-bearing.
    prior_advice = state.decision.llm_advice
    new_decision = decide(state.extracted_fields, state.original_input.email_text)
    if prior_advice is not None:
        resolved_advice = dict(prior_advice)
        resolved_advice["forced_approval"] = False
        resolved_advice["resolved_by"] = "human_override"
        new_decision.llm_advice = resolved_advice

    # When a human explicitly approves and there are no missing required fields,
    # force the path to auto_execute regardless of what the policy engine says.
    # The policy engine's approval gate has been satisfied by the human decision.
    if not state.extracted_fields.missing_fields:
        new_decision.path = "auto_execute"
        new_decision.approval_required = False
        new_decision.should_auto_execute = True
        new_decision.reason = (
            (new_decision.reason or "")
            + f"；人工审批通过（{req.review_note}）→ 允许执行"
        )
        new_decision.decision_rules.append("path_decision: human_approved -> auto_execute")
        new_decision.matched_rules.append("path_decision: human_approved -> auto_execute")

    # Rebuild plan + blockers against the patched fields so downstream /execute
    # and the reviewer see the updated picture.
    from action_planner import build_action_plan, render_recommended_action
    from blocker_builder import build_blockers
    new_decision.action_plan = build_action_plan(
        state.extracted_fields, case_id=state.run_id,
        llm_advice=new_decision.llm_advice,
    )
    new_decision.recommended_action = (
        render_recommended_action(new_decision.action_plan)
        or new_decision.recommended_action
    )
    new_decision.blockers = build_blockers(state.extracted_fields, new_decision)
    state.decision = new_decision

    if new_decision.path == "auto_execute":
        state.approval_state = ApprovalState(
            status="approved",
            review_note=req.review_note,
            overrides=overrides,
            decided_at=_now(),
        )
        save_case(state)
        log_event(
            req.run_id,
            "approval_completed",
            "success",
            f"补全通过，可继续执行；path={new_decision.path}",
            data={
                "approval_state": state.approval_state.model_dump(),
                "decision": new_decision.model_dump(),
                "extracted_fields": state.extracted_fields.model_dump(),
            },
        )
    else:
        # human pressed approve but data is still insufficient — stay pending
        state.approval_state = ApprovalState(
            status="pending",
            review_note=req.review_note,
            overrides=overrides,
            decided_at=_now(),
        )
        save_case(state)
        log_event(
            req.run_id,
            "approval_completed",
            "requires_review",
            f"审批提交但数据不足：path={new_decision.path}，{new_decision.reason}",
            data={
                "approval_state": state.approval_state.model_dump(),
                "decision": new_decision.model_dump(),
                "extracted_fields": state.extracted_fields.model_dump(),
            },
        )

    return state


# ========== /execute ==========

@app.post("/execute", response_model=CaseState)
def execute(req: ExecuteRequest) -> CaseState:
    return execute_case(req.run_id)


# ========== audit read endpoints ==========

@app.get("/runs/{run_id}", response_model=CaseState)
def get_run(run_id: str) -> CaseState:
    """Returns the canonical CaseState snapshot."""
    return _require_state(run_id)


@app.post("/runs/{run_id}/regenerate-reply", response_model=CaseState)
async def regenerate_reply(
    run_id: str,
    request: Request,
    prompt: str = Form(""),
) -> CaseState:
    state = _require_state(run_id)
    if request.headers.get("content-type", "").startswith("application/json"):
        payload = await request.json()
        prompt = (payload or {}).get("prompt", prompt)
    try:
        reply_draft = regenerate_reply_draft(state, prompt)
    except Exception as exc:
        # LLM unavailable: fall back to template draft rather than erroring the UI
        error_msg = str(exc)[:120]
        reply_draft = template_fallback_draft(state, error_msg)
        log_event(
            run_id,
            "reply_regenerate_fallback",
            "warn",
            f"LLM 不可用，切换模板回复: {error_msg}",
            data={"error": error_msg},
        )

    state.reply_draft = reply_draft
    save_case(state)
    log_event(
        run_id,
        "reply_regenerated",
        "success",
        f"reply regenerated via llm; confidence={reply_draft.confidence}",
        data={
            "prompt": prompt,
            "reply_draft": reply_draft.model_dump(),
        },
    )
    return state


@app.put("/runs/{run_id}/reply-draft", response_model=CaseState)
async def save_reply_draft(
    run_id: str,
    request: Request,
    subject: str = Form(""),
    body: str = Form(""),
    prompt: str = Form(""),
) -> CaseState:
    state = _require_state(run_id)
    if request.headers.get("content-type", "").startswith("application/json"):
        payload = await request.json()
        subject = (payload or {}).get("subject", subject)
        body = (payload or {}).get("body", body)
        prompt = (payload or {}).get("prompt", prompt)
    state.reply_draft.enabled = True
    state.reply_draft.subject = subject.strip() or state.reply_draft.subject
    state.reply_draft.body = body.strip()
    state.reply_draft.regeneration_prompt = prompt.strip()
    if state.reply_draft.mode == "none":
        state.reply_draft.mode = "draft_for_human"
    save_case(state)
    log_event(
        run_id,
        "reply_draft_saved",
        "success",
        "reply draft saved by operator",
        data={"reply_draft": state.reply_draft.model_dump()},
    )
    return state


@app.post("/runs/{run_id}/send-reply", response_model=CaseState)
async def send_reply(
    run_id: str,
    request: Request,
    subject: str = Form(""),
    body: str = Form(""),
) -> CaseState:
    state = _require_state(run_id)
    if request.headers.get("content-type", "").startswith("application/json"):
        payload = await request.json()
        subject = (payload or {}).get("subject", subject)
        body = (payload or {}).get("body", body)
    subject = subject.strip() or state.reply_draft.subject
    body = body.strip() or state.reply_draft.body
    if not subject or not body:
        raise HTTPException(status_code=400, detail="Reply subject and body are required")
    to_email = _reply_recipient(state)
    if not to_email:
        raise HTTPException(status_code=400, detail="No recipient email available for this case")

    adapter_registry = create_default_registry()
    adapter_name = build_system_profile().reply_adapter
    adapter = adapter_registry.get(adapter_name)
    response = adapter.execute(
        AdapterRequest(
            action="send_customer_reply",
            case_id=run_id,
            payload={
                "to_email": to_email,
                "subject": subject,
                "body": body,
                "mode": state.reply_draft.mode or "draft_for_human",
                "confidence": state.reply_draft.confidence,
            },
        )
    )
    if not response.success:
        raise HTTPException(status_code=502, detail=response.error or "Reply adapter failed")

    state.reply_draft.enabled = True
    state.reply_draft.subject = subject
    state.reply_draft.body = body
    state.execution_state.executed_actions.append("send_customer_reply")
    state.execution_state.reply_id = (response.result or {}).get("reply_id", "")
    state.execution_state.status = "executed"
    state.execution_state.message = "客户回复已发送"
    state.execution_state.adapter_calls.append(
        AdapterCall(
            adapter=adapter.name,
            input={
                "to_email": to_email,
                "subject": subject,
                "mode": state.reply_draft.mode or "draft_for_human",
            },
            output=response.result or {},
            latency_ms=response.latency_ms or 0.0,
            success=True,
            error=None,
        )
    )
    save_case(state)
    log_event(
        run_id,
        "reply_sent",
        "success",
        f"reply sent via {adapter.name}",
        data={
            "reply_id": state.execution_state.reply_id,
            "adapter": adapter.name,
            "reply_draft": state.reply_draft.model_dump(),
        },
    )
    return state


@app.get("/logs/{run_id}")
def get_logs_by_run_id(run_id: str):
    """Returns the structured event stream for this run."""
    events = get_logs(run_id)
    return {"run_id": run_id, "count": len(events), "events": events}


@app.get("/runs")
def list_all_runs():
    """Returns all saved CaseState snapshots."""
    cases = list_cases()
    return {
        "count": len(cases),
        "runs": [
            {
                "run_id": c["run_id"],
                "issue_type": c["issue_type"],
                "severity": c["severity"],
                "path": c["path"],
                "created_at": c["created_at"],
                "subject": c.get("subject", ""),
                "sender": c.get("sender", ""),
                "email_text": c.get("email_text", ""),
                "execution_state": {"status": c.get("execution_status", "")},
                "approval_state": {"status": c.get("approval_status", "")},
                "has_reply_draft": c.get("has_reply_draft", False),
            }
            for c in cases
        ],
    }


@app.get("/cases")
def list_cases_api(
    status: str = None,
    overdue: bool = False,
    limit: int = 50,
    offset: int = 0,
):
    """List cases with optional status filter, overdue-SLA filter, and pagination.

    overdue=true returns only cases where approval_state.status==pending and
    deadline_at is in the past. Computed on the fly — no scheduler needed.
    """
    from core.storage.database import list_case_states
    from core.state.case_state import load_case
    from sla import case_is_overdue

    cases = list_case_states(limit=limit, offset=offset)
    if status:
        cases = [c for c in cases if c.get("path") == status]

    if overdue:
        filtered = []
        for summary in cases:
            full = load_case(summary["run_id"])
            if full is None:
                continue
            if case_is_overdue(full):
                summary["approval_deadline"] = full.approval_state.deadline_at
                summary["approval_sla_minutes"] = full.approval_state.sla_minutes
                filtered.append(summary)
        cases = filtered

    return {
        "cases": cases,
        "limit": limit,
        "offset": offset,
        "count": len(cases),
        "overdue_filter": overdue,
    }


@app.get("/stats")
def get_database_stats():
    """Return database statistics."""
    return get_stats()


@app.get("/kb")
def list_kb():
    """Returns all KB rules and files."""
    from kb_index import build_kb_index
    from kb_retriever import KEYWORD_RULES
    index = build_kb_index()
    return {
        "keyword_rules": KEYWORD_RULES,
        "files": {doc["name"]: {"chunks": doc["chunks"], "status": doc["status"]} for doc in index["docs"]},
        "documents": index["docs"],
        "stats": index["stats"],
    }


@app.get("/kb/search")
def search_kb(query: str):
    """Search KB chunks for a query and return ranked chunk matches."""
    from kb_index import retrieve_chunks
    return {
        "query": query,
        "results": retrieve_chunks(query, limit=6),
    }


# ========== queue endpoints ==========

@app.post("/queue/trigger")
async def queue_trigger():
    """Manually trigger one ingestion cycle and enqueue emails."""
    result = await run_ingestion_cycle()
    return {"status": "triggered", "result": result}


@app.get("/queue/jobs/{job_id}")
async def queue_job_status(job_id: str):
    """Get the status of a queued job."""
    if _redis_pool is None:
        raise HTTPException(status_code=503, detail="Redis not connected")
    status = await get_job_status(_redis_pool, job_id)
    return status


@app.get("/queue/health")
async def queue_health():
    """Check queue and Redis health."""
    if _redis_pool is None:
        raise HTTPException(status_code=503, detail="Redis not connected")
    health = await get_queue_health(_redis_pool)
    return health


# ========== helpers ==========

def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
