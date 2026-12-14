"""
Shared converter: ExtractionService envelope -> legacy ExtractedFields.

Single source of truth. Previously duplicated in api/main.py and api/case_service.py;
the two copies had started to drift (e.g., missing_fields recomputation ordering).

Strategy:
    1. Build the rule-based baseline (proven on eval set).
    2. Overlay LLM-sourced values when the envelope marks them authoritative.
    3. Track provenance in field_sources so audit/UI can distinguish origin.
"""
from typing import Any, Dict

from decision import (
    classify_issue_type,
    classify_severity,
    compute_missing_fields,
    extract_identity,
    infer_rule_sources,
    product_area_for,
)
from kb_retriever import retrieve_rules

from core.state.case_state import ExtractedFields


_LLM_ISSUE_TYPE_MAP = {
    "login_issue": "login_failure",
    "billing_issue": "refund_request",
    "account_access": "login_failure",
    "payment_failed": "refund_request",
    "bug_report": "unknown",
    "feature_request": "unknown",
    "other": "unknown",
}

_SEV_ORDER = {"low": 0, "medium": 1, "high": 2}


def _overlay_severity(fields: ExtractedFields, env: Dict[str, Any]) -> None:
    node = env.get("severity", {}) or {}
    if node.get("source") != "llm":
        return
    value = node.get("value")
    if value not in ("low", "medium", "high", "critical"):
        return
    if value == "critical":
        value = "high"
    if _SEV_ORDER.get(value, 0) > _SEV_ORDER.get(fields.severity, 0):
        fields.severity = value
        fields.field_sources["severity"] = "llm"


def _overlay_issue_type(fields: ExtractedFields, env: Dict[str, Any]) -> None:
    node = env.get("issue_type", {}) or {}
    if node.get("source") != "llm":
        return
    raw = node.get("value")
    if not raw or fields.issue_type != "unknown":
        return
    mapped = _LLM_ISSUE_TYPE_MAP.get(raw, raw)
    if mapped == "unknown":
        return
    fields.issue_type = mapped
    fields.product_area = product_area_for(mapped)
    fields.field_sources["issue_type"] = "llm"
    fields.field_sources["product_area"] = "llm"


def _overlay_identity_clues(fields: ExtractedFields, env: Dict[str, Any]) -> None:
    node = env.get("identity_clues", {}) or {}
    if node.get("source") != "llm":
        return
    for clue in node.get("value", []) or []:
        if not isinstance(clue, dict):
            continue
        kind = clue.get("kind")
        value = clue.get("value", "")
        if not value:
            continue
        if kind == "account_id" and not fields.account_id:
            fields.account_id = value
            fields.field_sources["account_id"] = "llm"
        elif kind == "email" and not fields.email:
            fields.email = value
            if "@" in value:
                fields.domain = value.split("@", 1)[1]
            fields.field_sources["email"] = "llm"
            fields.field_sources["domain"] = "llm"
        elif kind == "name" and not fields.customer_name:
            fields.customer_name = value
            fields.field_sources["customer_name"] = "llm"


def _overlay_summaries(fields: ExtractedFields, env: Dict[str, Any]) -> None:
    for key, attr in (("issue_summary", "issue_summary"), ("evidence_summary", "evidence_summary")):
        node = env.get(key, {}) or {}
        if node.get("source") == "llm" and node.get("value"):
            setattr(fields, attr, node["value"])
            fields.field_sources[attr] = "llm"


def build_extracted_fields(envelope: Dict[str, Any], text: str, attachments: list = None) -> ExtractedFields:
    """Envelope + raw text -> ExtractedFields with provenance."""
    # --- 1. Rule baseline ---
    classification_rules: list[str] = []
    identity = extract_identity(text, classification_rules)
    if not identity["account_id"]:
        classification_rules.append("extract: 未匹配到 account_id")
    if not identity["customer_name"]:
        classification_rules.append("extract: 未匹配到 customer_name")

    issue_type = classify_issue_type(text, classification_rules)
    severity = classify_severity(text, classification_rules)
    classification_rules.extend(retrieve_rules(text))

    fields = ExtractedFields(
        issue_type=issue_type,
        severity=severity,
        product_area=product_area_for(issue_type),
        issue_summary=text[:80] + "..." if len(text) > 80 else text,
        account_id=identity["account_id"],
        email=identity["email"],
        domain=identity["domain"],
        company_name=identity["company_name"],
        plan=identity["plan"],
        customer_name=identity["customer_name"],
        classification_rules=classification_rules,
    )
    fields.field_sources = infer_rule_sources(fields)

    # --- 2. Overlay LLM ---
    _overlay_severity(fields, envelope)
    _overlay_issue_type(fields, envelope)
    _overlay_identity_clues(fields, envelope)
    _overlay_summaries(fields, envelope)

    # --- 3. Missing fields — compute once, then union LLM-suggested extras ---
    missing = compute_missing_fields(fields, text)
    env_missing = envelope.get("missing_fields", {}) or {}
    if env_missing.get("source") in ("llm", "merged"):
        for mf in env_missing.get("value", []) or []:
            if mf not in missing:
                missing.append(mf)
    fields.missing_fields = missing

    # --- 4. Attachment metadata ---
    if attachments:
        meta = []
        has_unreadable = False
        for a in attachments:
            filename = getattr(a, "filename", "")
            ct = getattr(a, "content_type", "")
            size = getattr(a, "size_bytes", 0)
            extracted = getattr(a, "extracted_text", "") or ""
            is_image = ct.startswith("image/") or any(
                filename.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff")
            )
            is_pdf = ct == "application/pdf" or filename.lower().endswith(".pdf")
            has_text = bool(extracted and not extracted.startswith("["))
            if is_image or (is_pdf and not has_text):
                has_unreadable = True
            meta.append({
                "filename": filename,
                "content_type": ct,
                "size_bytes": size,
                "has_text": has_text,
                "is_image": is_image,
            })
        fields.attachment_metadata = meta
        fields.has_unreadable_attachment = has_unreadable
        if has_unreadable:
            classification_rules.append("attachment: 检测到图片或不可读附件 -> has_unreadable_attachment=true")

    return fields
