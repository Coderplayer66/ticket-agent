"""
ExtractionMerger — combine rule-based and LLM extraction results.

Each field in ``rule_result`` and ``llm_result`` follows the envelope::

    {
        "value": <raw value>,
        "source": "rule" | "llm",
        "confidence": float | None,
        "evidence": str,
        "updated_by": str,
    }

The merger respects the per-field strategy defined in ``MERGE_POLICIES``.
"""
import re
from typing import Any, Dict, List, Optional, Tuple

from core.extraction.merge_policy import MERGE_POLICIES, SEVERITY_ORDER


class ExtractionMerger:
    VERSION = "merger:v1"

    def merge(
        self,
        rule_result: Dict[str, Dict[str, Any]],
        llm_result: Optional[Dict[str, Any]],
    ) -> Dict[str, Dict[str, Any]]:
        """
        Merge rule and LLM extraction results.

        If ``llm_result`` is None, returns a deep copy of ``rule_result``.
        """
        if llm_result is None:
            return self._deep_copy(rule_result)

        merged: Dict[str, Dict[str, Any]] = {}

        for field_name in MERGE_POLICIES:
            if field_name not in rule_result and field_name not in llm_result:
                continue

            policy = MERGE_POLICIES[field_name]
            strategy = policy["strategy"]

            rule_field = rule_result.get(field_name, {})
            llm_field = llm_result.get(field_name, {})

            if strategy == "llm_preferred":
                merged[field_name] = self._merge_llm_preferred(
                    field_name, rule_field, llm_field, policy
                )
            elif strategy == "max":
                merged[field_name] = self._merge_max(field_name, rule_field, llm_field)
            elif strategy == "union":
                merged[field_name] = self._merge_union(field_name, rule_field, llm_field)
            elif strategy == "union_with_verification":
                merged[field_name] = self._merge_union_with_verification(
                    field_name, rule_field, llm_field
                )
            elif strategy == "llm_only":
                merged[field_name] = self._merge_llm_only(field_name, rule_field, llm_field)
            else:
                # fallback: keep rule
                merged[field_name] = self._deep_copy_field(rule_field)

        return merged

    # ---------- strategy implementations ----------

    def _merge_llm_preferred(
        self,
        field_name: str,
        rule_field: Dict[str, Any],
        llm_field: Dict[str, Any],
        policy: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Use LLM if it has a value and confidence >= min_confidence."""
        min_confidence = policy.get("min_confidence", 0.0)
        llm_value = llm_field.get("value")
        llm_confidence = llm_field.get("confidence")

        has_value = llm_value is not None and llm_value != ""
        confidence_ok = llm_confidence is not None and llm_confidence >= min_confidence

        if has_value and confidence_ok:
            return {
                "value": llm_value,
                "source": "llm",
                "confidence": llm_confidence,
                "evidence": llm_field.get("evidence", ""),
                "updated_by": self.VERSION,
            }

        return self._deep_copy_field(rule_field)

    def _merge_max(
        self,
        field_name: str,
        rule_field: Dict[str, Any],
        llm_field: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Pick the more severe value from SEVERITY_ORDER."""
        rule_value = rule_field.get("value")
        llm_value = llm_field.get("value")

        rule_idx = SEVERITY_ORDER.index(rule_value) if rule_value in SEVERITY_ORDER else -1
        llm_idx = SEVERITY_ORDER.index(llm_value) if llm_value in SEVERITY_ORDER else -1

        if llm_idx > rule_idx:
            return {
                "value": llm_value,
                "source": "llm",
                "confidence": llm_field.get("confidence"),
                "evidence": llm_field.get("evidence", ""),
                "updated_by": self.VERSION,
            }

        return self._deep_copy_field(rule_field)

    def _merge_union(
        self,
        field_name: str,
        rule_field: Dict[str, Any],
        llm_field: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Merge two lists, deduplicating string elements."""
        rule_list = self._ensure_list(rule_field.get("value"))
        llm_list = self._ensure_list(llm_field.get("value"))

        combined = list(rule_list)
        for item in llm_list:
            if item not in combined:
                combined.append(item)

        evidence_parts = []
        if rule_list:
            evidence_parts.append(f"rule:{len(rule_list)}")
        if llm_list:
            evidence_parts.append(f"llm:{len(llm_list)}")

        return {
            "value": combined,
            "source": "merged",
            "confidence": None,
            "evidence": "; ".join(evidence_parts) if evidence_parts else "empty_union",
            "updated_by": self.VERSION,
        }

    def _merge_union_with_verification(
        self,
        field_name: str,
        rule_field: Dict[str, Any],
        llm_field: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Union lists, then verify identity clues:
        - email: regex validate format
        - account_id: must match ACC-<digits>
        If validation fails, downgrade strength to "weak".
        """
        rule_list = self._ensure_list(rule_field.get("value"))
        llm_list = self._ensure_list(llm_field.get("value"))

        # deduplicate by (kind, value) tuple
        seen: set = set()
        combined: List[Dict[str, Any]] = []

        for clue in rule_list + llm_list:
            if not isinstance(clue, dict):
                continue
            key = (clue.get("kind"), clue.get("value"))
            if key in seen:
                continue
            seen.add(key)

            # verification
            verified_clue = self._verify_identity_clue(dict(clue))
            combined.append(verified_clue)

        evidence_parts = []
        if rule_list:
            evidence_parts.append(f"rule:{len(rule_list)}")
        if llm_list:
            evidence_parts.append(f"llm:{len(llm_list)}")

        return {
            "value": combined,
            "source": "merged",
            "confidence": None,
            "evidence": "; ".join(evidence_parts) if evidence_parts else "empty_union",
            "updated_by": self.VERSION,
        }

    def _merge_llm_only(
        self,
        field_name: str,
        rule_field: Dict[str, Any],
        llm_field: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Unconditionally adopt the LLM value if present."""
        llm_value = llm_field.get("value")
        if llm_value is not None and llm_value != "":
            return {
                "value": llm_value,
                "source": "llm",
                "confidence": llm_field.get("confidence"),
                "evidence": llm_field.get("evidence", ""),
                "updated_by": self.VERSION,
            }
        # LLM failed → return None to signal missing extraction
        return {
            "value": None,
            "source": "llm",
            "confidence": llm_field.get("confidence"),
            "evidence": llm_field.get("evidence", "llm returned empty"),
            "updated_by": self.VERSION,
        }

    # ---------- helpers ----------

    @staticmethod
    def _verify_identity_clue(clue: Dict[str, Any]) -> Dict[str, Any]:
        """Validate clue format and downgrade strength if invalid."""
        kind = clue.get("kind")
        value = clue.get("value", "")
        strength = clue.get("strength", "weak")

        valid = True
        if kind == "email":
            valid = bool(re.fullmatch(r"[\w.-]+@[\w.-]+\.[a-zA-Z]{2,}", str(value)))
        elif kind == "account_id":
            valid = bool(re.fullmatch(r"ACC-\d+", str(value)))

        if not valid and strength != "weak":
            clue["strength"] = "weak"
            clue["_verification_failed"] = True

        return clue

    @staticmethod
    def _ensure_list(value: Any) -> List[Any]:
        if value is None:
            return []
        if isinstance(value, list):
            return list(value)
        return [value]

    def _deep_copy_field(self, field: Dict[str, Any]) -> Dict[str, Any]:
        """Deep-copy a field envelope (list values are also cloned)."""
        val = field.get("value")
        if isinstance(val, list):
            val = list(val)
        return {
            "value": val,
            "source": field.get("source", "rule"),
            "confidence": field.get("confidence"),
            "evidence": field.get("evidence", ""),
            "updated_by": field.get("updated_by", self.VERSION),
        }

    def _deep_copy(self, result: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
        return {k: self._deep_copy_field(v) for k, v in result.items()}
