# tests/test_eval_cases.py
# 验证 eval/expected.json 的格式质量，不需要真正跑 analyze

import json
import os
import pytest

CASES_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "eval", "expected.json"
)

VALID_LLM_MODES = {"off", "shadow", "merge"}


@pytest.fixture(scope="module")
def cases():
    with open(CASES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_has_20_cases(cases):
    """至少有 20 条用例"""
    assert len(cases) >= 20, f"只有 {len(cases)} 条，需要至少 20 条"


def test_case_ids_unique(cases):
    """case_id 唯一，没有重复"""
    ids = [c["case_id"] for c in cases]
    assert len(ids) == len(set(ids)), "存在重复的 case_id"


def test_required_fields_present(cases):
    """每条用例都有必要字段"""
    for case in cases:
        cid = case.get("case_id", "unknown")
        assert "case_id" in case, f"{cid}: 缺少 case_id"
        assert "description" in case, f"{cid}: 缺少 description"
        assert "input" in case, f"{cid}: 缺少 input"
        assert "expected" in case, f"{cid}: 缺少 expected"
        assert "email_text" in case["input"], f"{cid}: input 里缺少 email_text"
        assert isinstance(case["expected"], dict), f"{cid}: expected 必须是 dict"
        assert len(case["expected"]) > 0, f"{cid}: expected 不能为空"


def test_llm_mode_values_valid(cases):
    """llm_mode 只能是合法值"""
    for case in cases:
        mode = case.get("llm_mode")
        if mode is not None:
            assert mode in VALID_LLM_MODES, (
                f"{case['case_id']}: llm_mode='{mode}' 不合法，"
                f"只能是 {VALID_LLM_MODES}"
            )


def test_at_least_3_cases_with_llm_off(cases):
    """至少 3 条用例设置了 llm_mode='off'（测试兜底能力）"""
    off_cases = [c for c in cases if c.get("llm_mode") == "off"]
    assert len(off_cases) >= 3, (
        f"只有 {len(off_cases)} 条 llm_mode='off' 的用例，需要至少 3 条"
    )


def test_at_least_3_cases_with_severity(cases):
    """至少 3 条用例有 severity 断言（测试严重程度判断）"""
    severity_cases = [
        c for c in cases
        if any("severity" in k for k in c.get("expected", {}).keys())
    ]
    assert len(severity_cases) >= 3, (
        f"只有 {len(severity_cases)} 条有 severity 断言，需要至少 3 条"
    )


def test_at_least_2_cases_with_attachment(cases):
    """至少 2 条用例有 attachment_text（测试附件场景）"""
    att_cases = [
        c for c in cases
        if "attachment_text" in c.get("input", {})
    ]
    assert len(att_cases) >= 2, (
        f"只有 {len(att_cases)} 条有 attachment_text，需要至少 2 条"
    )


def test_expected_field_paths_parseable(cases):
    """
    验证 expected 里的点路径格式正确，不会因为路径写错导致
    get_by_path 永远返回 None（即 eval 永远'通过'）
    """
    KNOWN_TOP_KEYS = {
        "extracted", "decision", "approval", "execution",
        "status", "case_id", "original_input", "events"
    }
    for case in cases:
        for path in case.get("expected", {}).keys():
            top_key = path.split(".")[0]
            assert top_key in KNOWN_TOP_KEYS, (
                f"{case['case_id']}: 路径 '{path}' 的顶层 key "
                f"'{top_key}' 不在已知字段里，可能是笔误"
            )


def test_descriptions_are_informative(cases):
    """description 字段不能为空"""
    for case in cases:
        assert case.get("description", "").strip(), (
            f"{case['case_id']}: description 不能为空"
        )


def test_coverage_of_scenarios(cases):
    """验证 7 种场景都有覆盖（通过 description 前缀判断）"""
    scenarios = {
        "正常": 0,
        "缺字段": 0,
        "LLM": 0,
        "附件": 0,
        "severity": 0,
        "多语言": 0,
        "边界": 0,
    }
    for case in cases:
        desc = case.get("description", "")
        for scenario in scenarios:
            if scenario in desc:
                scenarios[scenario] += 1

    for scenario, count in scenarios.items():
        assert count >= 1, f"场景 '{scenario}' 没有对应用例"
