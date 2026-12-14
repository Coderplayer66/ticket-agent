"""
ExtractionService — orchestrates rule extraction, LLM extraction, and merge.

Takes three collaborators via dependency injection:
    - rule_extractor (RuleExtractor)
    - llm_extractor  (LLMExtractor)
    - merger         (ExtractionMerger)

Produces a merged result plus a structured event stream that can be sent to
audit_log or any downstream observer.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from core.extraction.llm_extractor import LLMExtractor
from core.extraction.merger import ExtractionMerger
from core.extraction.pdf_extractor import build_attachment_summary
from core.extraction.rule_extractor import RuleExtractor


class ExtractionService:
    ACTOR = "extraction_service"

    def __init__(
        self,
        rule_extractor: RuleExtractor,
        llm_extractor: LLMExtractor,
        merger: ExtractionMerger,
    ):
        self.rule_extractor = rule_extractor
        self.llm_extractor = llm_extractor
        self.merger = merger

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _event(
        event_type: str,
        actor: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        return {
            "event_type": event_type,
            "ts": ExtractionService._now_iso(),
            "actor": actor,
            "payload": payload,
        }

    def extract(
        self,
        email_text: str,
        subject: str = "",
        attachments: List[Any] = None,
    ) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Run the full extraction pipeline: rule → LLM → merge.

        Returns
        -------
        merged_result : dict
            Field-envelope dict produced by the merger.
        rule_result : dict
            Raw rule extractor envelope output.
        llm_result : dict
            Raw LLM extractor envelope output (may be empty dict on failure).
        events : list[dict]
            Canonical events: extraction_completed, llm_extraction_attempted,
            extraction_merged.
        """
        attachments = attachments or []
        events: List[Dict[str, Any]] = []

        # Build attachment summary for LLM prompt
        attachment_dicts = [
            {"filename": getattr(a, "filename", ""), "extracted_text": getattr(a, "extracted_text", "") or ""}
            for a in attachments
        ]
        attachment_summary = build_attachment_summary(attachment_dicts)

        # 1. Rule extraction
        rule_result = self.rule_extractor.extract(email_text, subject)
        events.append(
            self._event(
                event_type="extraction_completed",
                actor=self.ACTOR,
                payload={
                    "engine": "rule",
                    "fields": list(rule_result.keys()),
                    "source": "rule",
                },
            )
        )

        # 2. LLM extraction
        llm_result, call_record = self.llm_extractor.extract(
            email_text=email_text,
            subject=subject,
            attachments=attachments,
            attachment_text=attachment_summary,
        )
        events.append(
            self._event(
                event_type="llm_extraction_attempted",
                actor=self.ACTOR,
                payload=call_record,
            )
        )

        # 3. Merge
        # In shadow mode, keep the raw envelope for display but do NOT let it
        # influence merged business logic.
        llm_for_merge = llm_result if self.llm_extractor.mode != "shadow" else None
        merged_result = self.merger.merge(rule_result, llm_for_merge)
        source_map = {
            field: envelope.get("source", "unknown")
            for field, envelope in merged_result.items()
        }
        events.append(
            self._event(
                event_type="extraction_merged",
                actor=self.ACTOR,
                payload={
                    "field_sources": source_map,
                    "llm_status": call_record.get("status"),
                },
            )
        )

        return merged_result, rule_result, llm_result, events
