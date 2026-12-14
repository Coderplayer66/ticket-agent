"""
Pydantic v2 schema for LLM-structured extraction output.

`ExtractionLLMOutput` validates every field returned by the LLM, including
confidence scores (0–1) and optional evidence strings.  It also enforces
enumerated values for issue_type / product_area / severity / identity_clues.
"""
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from core.extraction.merge_policy import ISSUE_TYPE_ENUM, PRODUCT_AREA_ENUM


# ---------- sub-models ----------

class IdentityClue(BaseModel):
    """One identity clue extracted from the email."""
    kind: Literal["email", "account_id", "order_id", "phone", "name", "other"]
    value: str
    strength: Literal["strong", "weak"]


# ---------- main output model ----------

class ExtractionLLMOutput(BaseModel):
    """
    Structured output produced by the LLM extractor.

    Every semantic field carries a paired `_confidence` (float 0–1) and an
    optional `_evidence` string explaining *why* the LLM chose that value.
    """

    # --- issue_type ---
    issue_type: Optional[str] = None
    issue_type_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    issue_type_evidence: Optional[str] = None

    # --- severity ---
    severity: Optional[str] = None
    severity_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    severity_evidence: Optional[str] = None

    # --- product_area ---
    product_area: Optional[str] = None
    product_area_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    product_area_evidence: Optional[str] = None

    # --- identity_clues ---
    identity_clues: List[IdentityClue] = Field(default_factory=list)
    identity_clues_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    identity_clues_evidence: Optional[str] = None

    # --- missing_fields ---
    missing_fields: List[str] = Field(default_factory=list)
    missing_fields_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    missing_fields_evidence: Optional[str] = None

    # --- issue_summary ---
    issue_summary: Optional[str] = None
    issue_summary_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    issue_summary_evidence: Optional[str] = None

    # --- evidence_summary ---
    evidence_summary: Optional[str] = None
    evidence_summary_confidence: float = Field(ge=0.0, le=1.0, default=0.0)
    evidence_summary_evidence: Optional[str] = None

    # ---------- validators ----------

    @field_validator("issue_type")
    @classmethod
    def _check_issue_type(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ISSUE_TYPE_ENUM:
            raise ValueError(f"issue_type must be one of {ISSUE_TYPE_ENUM}, got {v!r}")
        return v

    @field_validator("product_area")
    @classmethod
    def _check_product_area(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in PRODUCT_AREA_ENUM:
            raise ValueError(f"product_area must be one of {PRODUCT_AREA_ENUM}, got {v!r}")
        return v

    @field_validator("severity")
    @classmethod
    def _check_severity(cls, v: Optional[str]) -> Optional[str]:
        allowed = {"low", "medium", "high", "critical"}
        if v is not None and v not in allowed:
            raise ValueError(f"severity must be one of {allowed}, got {v!r}")
        return v
