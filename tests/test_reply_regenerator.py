import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "api"))

from core.state.case_state import (
    CaseState,
    Decision,
    ExtractedFields,
    OriginalInput,
    ReplyDraft,
)
import reply_regenerator as reg


def _build_state() -> CaseState:
    return CaseState(
        run_id="run-1",
        original_input=OriginalInput(
            subject="Repeated billing for my subscription",
            email_text="I was charged twice for the same subscription renewal and need help understanding the next step.",
        ),
        extracted_fields=ExtractedFields(
            issue_type="refund_request",
            severity="low",
            product_area="billing",
            issue_summary="Customer was charged twice for the same renewal",
            evidence_summary="Customer says two charges appeared on the same day",
            customer_name="Alex",
            account_id="ACC-9",
        ),
        decision=Decision(
            path="approval",
            risk_level="中",
            reason="Billing disputes need review before a final commitment is sent.",
        ),
        reply_draft=ReplyDraft(
            enabled=True,
            mode="draft_for_human",
            subject="Re: Billing question",
            body="Thanks for contacting support. We will review your billing issue.",
            confidence=0.61,
            requires_human_review=True,
            sources=["kb_ref: billing_policy.md (score=0.82)"],
        ),
    )


class _FakeResponse:
    def __init__(self, payload: dict):
        self.choices = [type("Choice", (), {"message": type("Msg", (), {"content": json.dumps(payload)})()})()]


class _FakeClient:
    def __init__(self, payload: dict, call_record: dict | None = None):
        self._call_record = call_record if call_record is not None else {}

        def _create(*_args, **kwargs):
            self._call_record["kwargs"] = kwargs
            return _FakeResponse(payload)

        self.chat = type(
            "Chat",
            (),
            {
                "completions": type(
                    "Completions",
                    (),
                    {"create": _create},
                )()
            },
        )()


def test_regenerate_reply_uses_rag_sources_and_prompt(monkeypatch):
    call_record = {}
    monkeypatch.setattr(reg, "LLMConfig", lambda: type("Cfg", (), {
        "enabled": True,
        "api_key": "test-key",
        "base_url": "https://example.com/v1",
        "model": "deepseek-chat",
        "timeout": 30,
    })())
    monkeypatch.setattr(
        reg,
        "retrieve_chunks",
        lambda *_args, **_kwargs: [
            {
                "file_name": "billing_policy.md",
                "score": 0.84,
                "matched_terms": ["billing", "charged"],
                "content": "If a customer reports duplicate renewal charges, acknowledge the issue and explain the billing review process.",
            }
        ],
    )
    monkeypatch.setattr(
        reg,
        "OpenAI",
        lambda **_kwargs: _FakeClient(
            {
                "subject": "Re: About your renewal billing question",
                "body": "Alex, we reviewed your note about the duplicate renewal charge and have queued a billing verification on our side. We will confirm the charge review result in a follow-up update after the finance check is complete.",
                "confidence": 0.83,
                "requires_human_review": False,
                "reasoning_summary": "Grounded the reply in the billing policy chunk and made the next step explicit.",
                "thinking_trace": [
                    "Reviewed the duplicate billing complaint context.",
                    "Used the retrieved billing policy note for grounding.",
                    "Made the billing review next step explicit in the customer reply.",
                ],
                "sources": ["billing_policy.md", "case_context"],
            },
            call_record,
        ),
    )

    draft = reg.regenerate_reply_draft(_build_state(), "Make the next step more specific.")
    llm_prompt = call_record["kwargs"]["messages"][1]["content"]

    assert draft.enabled is True
    assert draft.mode == "llm_reply"
    assert "billing verification" in draft.body
    assert "billing_policy.md" in " ".join(draft.sources)
    assert "Grounded the reply" in draft.reasoning_summary
    assert "Make the next step more specific." in llm_prompt
    assert "Customer email:" in llm_prompt
    assert "Existing draft:" not in llm_prompt
    assert "Retrieved RAG context:" not in llm_prompt


def test_regenerate_reply_downgrades_sensitive_promises(monkeypatch):
    monkeypatch.setattr(reg, "LLMConfig", lambda: type("Cfg", (), {
        "enabled": True,
        "api_key": "test-key",
        "base_url": "https://example.com/v1",
        "model": "deepseek-chat",
        "timeout": 30,
    })())
    monkeypatch.setattr(reg, "retrieve_chunks", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        reg,
        "OpenAI",
        lambda **_kwargs: _FakeClient(
            {
                "subject": "Re: Billing refund",
                "body": "Alex, we will refund the duplicate renewal charge immediately and guarantee the correction today.",
                "confidence": 0.79,
                "requires_human_review": False,
                "reasoning_summary": "Drafted a direct resolution reply.",
                "thinking_trace": ["Reviewed billing issue", "Drafted direct promise", "Prepared response"],
                "sources": ["case_context"],
            }
        ),
    )

    draft = reg.regenerate_reply_draft(_build_state(), "")

    assert draft.enabled is True
    assert draft.mode == "draft_for_human"
    assert draft.requires_human_review is True
    assert "安全规则" in draft.rationale


def test_regenerate_reply_normalizes_string_thinking_trace(monkeypatch):
    monkeypatch.setattr(reg, "LLMConfig", lambda: type("Cfg", (), {
        "enabled": True,
        "api_key": "test-key",
        "base_url": "https://example.com/v1",
        "model": "deepseek-chat",
        "timeout": 30,
        "max_retries": 0,
        "reply_timeout": 30,
    })())
    monkeypatch.setattr(reg, "retrieve_chunks", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        reg,
        "OpenAI",
        lambda **_kwargs: _FakeClient(
            {
                "subject": "Re: Billing question",
                "body": "Alex, we received your note and are reviewing the export issue.",
                "confidence": 0.81,
                "requires_human_review": False,
                "reasoning_summary": "Converted the reply into a concise support email.",
                "thinking_trace": "1. Parse customer issue\n2. Confirm receipt\n3. Explain next step",
                "sources": "customer_email",
            }
        ),
    )

    draft = reg.regenerate_reply_draft(_build_state(), "Keep it concise.")

    assert draft.thinking_trace == [
        "Parse customer issue",
        "Confirm receipt",
        "Explain next step",
    ]
    assert draft.sources == ["customer_email"]


def test_regenerate_reply_collapses_character_level_thinking_trace(monkeypatch):
    monkeypatch.setattr(reg, "LLMConfig", lambda: type("Cfg", (), {
        "enabled": True,
        "api_key": "test-key",
        "base_url": "https://example.com/v1",
        "model": "deepseek-chat",
        "timeout": 30,
        "max_retries": 0,
        "reply_timeout": 30,
    })())
    monkeypatch.setattr(reg, "retrieve_chunks", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(
        reg,
        "OpenAI",
        lambda **_kwargs: _FakeClient(
            {
                "subject": "Re: Billing question",
                "body": "Alex, we received your note and will update you after the review.",
                "confidence": 0.81,
                "requires_human_review": False,
                "reasoning_summary": "Rewrote the reply into a clearer support message.",
                "thinking_trace": ["解", "析", "客", "户", "问", "题"],
                "sources": ["customer_email"],
            }
        ),
    )

    draft = reg.regenerate_reply_draft(_build_state(), "Make it clearer.")

    assert draft.thinking_trace == ["分析客户问题"]
