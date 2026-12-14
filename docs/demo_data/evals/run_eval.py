"""
Eval runner.

Supports two expected-output formats side by side:

1. Legacy flat:  {expected_issue_type, expected_path, expected_severity, ...}
2. Point-path:   {assertions: [{path: "decision.path", equals: "..."}]}

The point-path format is the target — it exercises the full CaseState shape
(including schema_version and extracted_fields.field_sources.*) so regressions
in source tracking or schema version surface here before they reach prod.
"""
import json
from typing import Any

import requests

API_URL = "http://127.0.0.1:8000/analyze"


def load_json(path: str):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _dig(obj: Any, path: str) -> Any:
    """Walk a dotted path like 'extracted_fields.field_sources.account_id'."""
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            if part not in cur:
                return _MISSING
            cur = cur[part]
        else:
            return _MISSING
    return cur


_MISSING = object()


def _run_point_path(case_id: str, actual: dict, assertions: list) -> dict:
    """New format. Every assertion must pass for PASS."""
    failures = []
    for a in assertions:
        path = a["path"]
        got = _dig(actual, path)
        if "equals" in a:
            if got != a["equals"]:
                failures.append(f"{path}={got!r} (expected {a['equals']!r})")
        else:
            failures.append(f"{path}: unsupported assertion {a}")

    # convenience fields for the pretty-printer
    return {
        "case_id": case_id,
        "format": "point-path",
        "issue_type": _dig(actual, "extracted_fields.issue_type"),
        "path": _dig(actual, "decision.path"),
        "severity": _dig(actual, "extracted_fields.severity"),
        "result": "PASS" if not failures else "FAIL",
        "reason": "; ".join(failures) if failures else f"全部通过 ({len(assertions)} 条断言)",
    }


def _run_legacy_flat(case_id: str, actual: dict, expected: dict) -> dict:
    # /analyze carries both nested and compat-flat fields; read from nested to
    # make the legacy runner future-proof.
    fields = actual.get("extracted_fields", {}) or {}
    decision = actual.get("decision", {}) or {}
    actual_flat = {
        "issue_type": fields.get("issue_type"),
        "path": decision.get("path"),
        "severity": fields.get("severity"),
    }

    checks = {
        "issue_type": actual_flat["issue_type"] == expected["expected_issue_type"],
        "path": actual_flat["path"] == expected["expected_path"],
        "severity": actual_flat["severity"] == expected["expected_severity"],
    }
    passed = all(checks.values())

    reasons = []
    for field, ok in checks.items():
        if not ok:
            reasons.append(
                f"{field}={actual_flat.get(field, 'N/A')} (预期={expected[f'expected_{field}']})"
            )

    return {
        "case_id": case_id,
        "format": "legacy-flat",
        "issue_type": actual_flat.get("issue_type", "N/A"),
        "path": actual_flat.get("path", "N/A"),
        "severity": actual_flat.get("severity", "N/A"),
        "result": "PASS" if passed else "FAIL",
        "reason": "; ".join(reasons) if reasons else "全部匹配",
    }


def run_eval():
    cases = load_json("cases.json")
    expected_list = load_json("expected.json")
    expected_map = {e["case_id"]: e for e in expected_list}

    results = []

    for case in cases:
        case_id = case["case_id"]
        expected = expected_map.get(case_id)
        if not expected:
            continue

        try:
            res = requests.post(API_URL, json={"email_text": case["email_text"]}, timeout=30)
            res.raise_for_status()
            actual = res.json()
        except Exception as e:
            results.append({
                "case_id": case_id,
                "format": "error",
                "issue_type": "ERROR",
                "path": "ERROR",
                "severity": "ERROR",
                "result": "FAIL",
                "reason": f"接口异常: {e}",
            })
            continue

        if "assertions" in expected:
            results.append(_run_point_path(case_id, actual, expected["assertions"]))
        else:
            results.append(_run_legacy_flat(case_id, actual, expected))

    # table
    print("\n" + "=" * 90)
    print(f"{'case_id':<30} {'format':<12} {'issue_type':<16} {'path':<12} {'severity':<8} {'result':<6}")
    print("-" * 90)
    for r in results:
        print(f"{r['case_id']:<30} {r['format']:<12} {str(r['issue_type']):<16} {str(r['path']):<12} {str(r['severity']):<8} {r['result']:<6}")
    print("=" * 90)

    total = len(results)
    passed = sum(1 for r in results if r["result"] == "PASS")
    print(f"\n总计: {passed}/{total} 通过")

    fails = [r for r in results if r["result"] == "FAIL"]
    if fails:
        print("\n失败详情:")
        for r in fails:
            print(f"  [{r['case_id']}] {r['reason']}")

    print("\n" + "=" * 90)
    print("JSON 结果:")
    print("=" * 90)
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run_eval()
