"""
Report generator.

Usage:
    python report.py [--input eval/results/run_xxxx.json] [--output report.md]
"""

import argparse
import glob
import json
import os
from typing import Any, Dict, List


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RESULTS_DIR = os.path.join(BASE_DIR, "results")
DEFAULT_OUTPUT_PATH = os.path.join(BASE_DIR, "report.md")

DEFAULT_PASS_RATE_GATE = 0.85
DEFAULT_KEY_FIELD_GATES = {
    "issue_type": 0.85,
    "severity": 0.9,
    "path": 0.9,
}


def load_result(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def find_latest_result(results_dir: str = DEFAULT_RESULTS_DIR) -> str:
    pattern = os.path.join(results_dir, "run_*.json")
    files = glob.glob(pattern)
    if not files:
        raise FileNotFoundError(f"No result files found in {results_dir}")
    return max(files, key=os.path.getmtime)


def _render_table(headers: List[str], rows: List[List[str]]) -> str:
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _field_accuracy(layered: Dict[str, Any], field_name: str) -> float:
    return layered.get("by_field", {}).get(field_name, {}).get("accuracy", 0.0)


def _build_verdict(
    pass_rate: float,
    layered: Dict[str, Any],
    pass_rate_gate: float = DEFAULT_PASS_RATE_GATE,
    key_field_gates: Dict[str, float] | None = None,
) -> str:
    key_field_gates = key_field_gates or DEFAULT_KEY_FIELD_GATES
    failing_fields = [
        f"{field}={_field_accuracy(layered, field):.1%} < {gate:.0%}"
        for field, gate in key_field_gates.items()
        if _field_accuracy(layered, field) < gate
    ]

    if pass_rate == 0.0:
        return "❌ 系统不可用，禁止上线"
    if pass_rate < pass_rate_gate:
        return (
            f"❌ 未达到发布门槛：总体通过率 {pass_rate:.1%} < {pass_rate_gate:.0%}"
            + (f"；关键字段未达标：{', '.join(failing_fields)}" if failing_fields else "")
        )
    if failing_fields:
        return f"⚠️ 总体通过率达标，但关键字段未达标：{', '.join(failing_fields)}"
    return "✅ 评测达标，可进入下一阶段验证"


def generate_report(data: dict) -> str:
    overall = data.get("overall", {})
    layered = data.get("layered", {})
    results = data.get("results", [])
    timestamp = data.get("timestamp", "unknown")

    lines: List[str] = []
    lines.append("# 评测报告")
    lines.append(f"\n生成时间: {timestamp}")

    # Overall
    lines.append("\n## 总体指标")
    total = overall.get("total", 0)
    passed = overall.get("passed", 0)
    acc = overall.get("accuracy", 0)
    lines.append(f"- **通过**: {passed}/{total} ({acc:.1%})")
    lines.append(f"- **结论**: {_build_verdict(acc, layered)}")

    # By field
    lines.append("\n## 按字段准确率")
    by_field = layered.get("by_field", {})
    if by_field:
        headers = ["字段", "正确数", "总数", "准确率", "错误示例"]
        rows = []
        for field, s in by_field.items():
            err_preview = "; ".join(s.get("errors", [])[:2]) or "—"
            rows.append([
                f"`{field}`",
                str(s["correct"]),
                str(s["total"]),
                f"{s['accuracy']:.1%}",
                err_preview,
            ])
        lines.append(_render_table(headers, rows))
    else:
        lines.append("_无字段级数据_")

    # By source
    lines.append("\n## 按来源准确率")
    by_source = layered.get("by_source", {})
    if by_source:
        headers = ["来源", "正确数", "总数", "准确率", "说明"]
        rows = []
        for src, s in by_source.items():
            note = ""
            if src == "rule":
                note = "规则引擎输出"
            elif src == "llm":
                note = "大模型输出"
            elif src == "human_override":
                note = "人工覆盖"
            elif src == "unset":
                note = "未提取"
            rows.append([
                f"`{src}`",
                str(s["correct"]),
                str(s["total"]),
                f"{s['accuracy']:.1%}",
                note,
            ])
        lines.append(_render_table(headers, rows))
    else:
        lines.append("_无来源级数据_")

    # Failure detail
    fails = [r for r in results if r.get("result") == "FAIL"]
    if fails:
        lines.append("\n## 失败详情")
        for r in fails:
            lines.append(f"\n### {r['case_id']}")
            lines.append(f"- **原因**: {r['reason']}")

    # Optimization suggestions
    lines.append("\n## 优化建议")
    suggestions = []

    rule_acc = by_source.get("rule", {}).get("accuracy", 1.0)
    llm_acc = by_source.get("llm", {}).get("accuracy", 1.0)

    if rule_acc < 0.8:
        suggestions.append(f"- **规则引擎准确率偏低** ({rule_acc:.1%})，建议审查 `policies/` 中 YAML 规则的覆盖度，补充边缘 case。")
    if "llm" in by_source and llm_acc < rule_acc:
        suggestions.append(f"- **LLM 准确率低于规则引擎** (LLM {llm_acc:.1%} vs Rule {rule_acc:.1%})，建议检查 prompt 模板或调整 merge policy。")
    for field_name, gate in DEFAULT_KEY_FIELD_GATES.items():
        field_acc = _field_accuracy(layered, field_name)
        if field_acc < gate:
            suggestions.append(
                f"- **关键字段 `{field_name}` 未达发布门槛** ({field_acc:.1%} < {gate:.0%})，需要先修复再讨论上线。"
            )
    if not suggestions:
        suggestions.append("- 当前各来源准确率均处于健康水平，暂无显著优化点。")

    lines.extend(suggestions)
    lines.append("")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="生成评测报告")
    parser.add_argument("--input", default=None, help="评测结果 JSON 路径")
    parser.add_argument("--output", default=DEFAULT_OUTPUT_PATH, help="输出 Markdown 文件路径")
    args = parser.parse_args()

    input_path = args.input or find_latest_result()
    print(f"读取评测结果: {input_path}")
    data = load_result(input_path)

    report = generate_report(data)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"报告已生成: {args.output}")


if __name__ == "__main__":
    main()
