"""
LLMExtractor — structured field extraction backed by an LLM.

Supports both Anthropic Claude (native) and OpenAI-compatible APIs
(including third-party proxies like one-api / new-api).

Lifecycle:
    1. Load prompt YAML from prompts/extraction/{version}.yaml
    2. Render system + user messages
    3. Call LLM API (Claude native or OpenAI-compatible)
    4. Parse → Pydantic validate (ExtractionLLMOutput)
    5. Retry on parse/validation failure up to max_retries
    6. Return (extracted_dict, call_record)

Shadow mode (mode="shadow"): calls the LLM, logs the record, but returns
extracted_dict=None so the merge layer ignores it.
"""
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

from core.extraction.llm_schema import ExtractionLLMOutput
from core.extraction.merge_policy import ISSUE_TYPE_ENUM, PRODUCT_AREA_ENUM
from core.privacy.pii_redactor import redact_pii


def _detect_provider(api_key: str, base_url: Optional[str]) -> str:
    """Heuristic to pick the API flavour."""
    if base_url is None:
        # No override → look at key prefix
        if api_key.startswith("sk-ant"):
            return "anthropic"
        return "openai"
    # Base URL hints
    url = base_url.lower()
    if "anthropic" in url:
        return "anthropic"
    return "openai"


class LLMExtractor:
    def __init__(
        self,
        api_key: str,
        model: str,
        prompt_version: str,
        max_retries: int = 2,
        timeout: float = 10.0,
        enabled: bool = True,
        mode: str = "merge",
        base_url: Optional[str] = None,
    ):
        self.api_key = api_key
        self.model = model
        self.prompt_version = prompt_version
        self.max_retries = max_retries
        self.timeout = timeout
        self.enabled = enabled
        self.mode = mode
        self.base_url = base_url
        self.provider = _detect_provider(api_key, base_url)
        self._client = None
        if api_key:
            if self.provider == "anthropic":
                from anthropic import Anthropic
                self._client = Anthropic(api_key=api_key, base_url=base_url)
            else:
                from openai import OpenAI
                self._client = OpenAI(api_key=api_key, base_url=base_url)

    # ---------- internal helpers ----------

    def _load_prompt(self) -> Tuple[str, str]:
        """
        Load system and user template from
        ``prompts/extraction/{prompt_version}.yaml``.
        """
        prompt_path = (
            Path(__file__).resolve().parent.parent.parent
            / "prompts"
            / "extraction"
            / f"{self.prompt_version}.yaml"
        )
        if not prompt_path.exists():
            raise FileNotFoundError(f"prompt file not found: {prompt_path}")

        with open(prompt_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        system = data.get("system", "")
        user_template = data.get("user_template", "")
        return system, user_template

    @staticmethod
    def _render_prompt(
        user_template: str,
        email_text: str,
        subject: str,
        attachments: List[Any],
        attachment_text: str = "（无附件）",
    ) -> str:
        """
        Replace placeholders in the user template.
        Uses ``str.replace`` so JSON examples with braces inside the template
        are not accidentally interpreted as format placeholders.
        """
        return (
            user_template
            .replace("{subject}", subject)
            .replace("{email_text}", email_text)
            .replace("{attachments}", str(attachments))
            .replace("{attachment_text}", attachment_text)
            .replace("{issue_type_enum}", ", ".join(ISSUE_TYPE_ENUM))
            .replace("{product_area_enum}", ", ".join(PRODUCT_AREA_ENUM))
        )

    @staticmethod
    def _to_envelope(flat: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """
        Convert flat ExtractionLLMOutput dict into the envelope format
        expected by ExtractionMerger.
        """
        envelope: Dict[str, Dict[str, Any]] = {}
        field_names = [
            "issue_type",
            "severity",
            "product_area",
            "identity_clues",
            "missing_fields",
            "issue_summary",
            "evidence_summary",
        ]
        for name in field_names:
            value = flat.get(name)
            confidence = flat.get(f"{name}_confidence", 0.0)
            evidence = flat.get(f"{name}_evidence")
            if value is not None or confidence > 0:
                envelope[name] = {
                    "value": value,
                    "source": "llm",
                    "confidence": confidence,
                    "evidence": evidence or "",
                    "updated_by": "llm_extractor",
                }
        return envelope

    # ---------- public API ----------

    def extract(
        self,
        email_text: str,
        subject: str = "",
        attachments: Optional[List[Any]] = None,
        attachment_text: str = "（无附件）",
    ) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
        """
        Extract fields from an email via LLM.

        Returns
        -------
        extracted_dict : dict or None
            Validated ExtractionLLMOutput as a plain dict.  None when disabled,
            shadow mode, or every retry failed.
        call_record : dict
            Structured metadata about the call (status, latency, tokens, etc.).
        """
        attachments = attachments or []
        call_record: Dict[str, Any] = {
            "status": "pending",
            "model": self.model,
            "provider": self.provider,
            "prompt_version": self.prompt_version,
            "latency_ms": 0.0,
            "tokens_in": 0,
            "tokens_out": 0,
            "error": None,
        }

        if not self.enabled or self._client is None:
            call_record["status"] = "skipped"
            call_record["error"] = "LLM disabled or missing API key"
            return None, call_record

        # --- redact sensitive PII before external LLM call ---
        redacted_body = redact_pii(email_text, redact_emails=False)
        redacted_subject = redact_pii(subject, redact_emails=False)
        redacted_attach = redact_pii(attachment_text, redact_emails=False)
        combined_pii: Dict[str, int] = {}
        for part in (redacted_body, redacted_subject, redacted_attach):
            for k, v in part.counts.items():
                combined_pii[k] = combined_pii.get(k, 0) + v
        call_record["pii_redacted"] = combined_pii

        # --- load & render prompt ---
        try:
            system_msg, user_template = self._load_prompt()
            user_msg = self._render_prompt(
                user_template,
                redacted_body.text,
                redacted_subject.text,
                attachments,
                redacted_attach.text,
            )
        except Exception as exc:
            call_record["status"] = "failed"
            call_record["error"] = f"prompt_load: {type(exc).__name__}: {exc}"
            return None, call_record

        # --- call with retries ---
        last_error = ""
        for attempt in range(self.max_retries + 1):
            t0 = time.perf_counter()
            try:
                if self.provider == "anthropic":
                    resp = self._client.messages.create(
                        model=self.model,
                        max_tokens=2048,
                        temperature=0.0,
                        system=system_msg,
                        messages=[{"role": "user", "content": user_msg}],
                        timeout=self.timeout,
                    )
                    latency_ms = (time.perf_counter() - t0) * 1000.0
                    call_record["latency_ms"] = round(latency_ms, 3)

                    if resp.usage:
                        call_record["tokens_in"] = resp.usage.input_tokens
                        call_record["tokens_out"] = resp.usage.output_tokens

                    raw = resp.content[0].text if resp.content else "{}"
                else:
                    messages: List[Dict[str, str]] = []
                    if system_msg:
                        messages.append({"role": "system", "content": system_msg})
                    messages.append({"role": "user", "content": user_msg})

                    resp = self._client.chat.completions.create(
                        model=self.model,
                        messages=messages,
                        temperature=0.0,
                        max_tokens=2048,
                        timeout=self.timeout,
                    )
                    latency_ms = (time.perf_counter() - t0) * 1000.0
                    call_record["latency_ms"] = round(latency_ms, 3)

                    if resp.usage:
                        call_record["tokens_in"] = resp.usage.prompt_tokens
                        call_record["tokens_out"] = resp.usage.completion_tokens

                    raw = resp.choices[0].message.content if resp.choices else "{}"

                # Strip markdown code fences (```json ... ```) if present
                raw = raw.strip()
                if raw.startswith("```"):
                    raw = raw[raw.find("\n") + 1 :]
                if raw.endswith("```"):
                    raw = raw[: raw.rfind("```")].strip()

                parsed = json.loads(raw)
                validated = ExtractionLLMOutput.model_validate(parsed)

                call_record["status"] = "success"

                envelope = self._to_envelope(validated.model_dump())
                # Always return the envelope so upstream can display it;
                # shadow/merge policy is handled by ExtractionService.
                return envelope, call_record

            except Exception as exc:
                latency_ms = (time.perf_counter() - t0) * 1000.0
                call_record["latency_ms"] = round(latency_ms, 3)
                last_error = f"{type(exc).__name__}: {exc}"
                call_record["error"] = last_error
                # loop again if retries remain

        # exhausted retries
        call_record["status"] = "failed"
        call_record["error"] = f"exhausted {self.max_retries} retries; last: {last_error}"
        return None, call_record
