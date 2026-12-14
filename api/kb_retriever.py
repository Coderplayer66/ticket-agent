from __future__ import annotations

from kb_index import load_kb_files, retrieve_file_summaries


KEYWORD_RULES = {
    "登录": "登录认证相关故障处理规则",
    "导出": "仪表盘导出/报表生成故障规则",
    "退款": "退款/扣费争议审批规则（需人工审批）",
    "影响订单": "P0-紧急：影响订单流程的严重故障",
    "无法使用": "P0-紧急：核心功能无法使用的严重故障",
    "全部用户": "P0-紧急：全部用户受影响的全局故障",
    "关闭工单": "高风险动作：关单需客户确认",
    "恢复配置": "高风险动作：修改配置需人工审批",
    "修改配置": "高风险动作：修改配置需人工审批",
}


def retrieve_rules(email_text: str) -> list[str]:
    matched_rules: list[str] = []
    for keyword, rule_summary in KEYWORD_RULES.items():
        if keyword in email_text:
            matched_rules.append(rule_summary)

    seen = set()
    unique_rules = []
    for rule in matched_rules:
        if rule not in seen:
            seen.add(rule)
            unique_rules.append(rule)

    for item in retrieve_file_summaries(email_text, limit=4):
        if item not in seen:
            seen.add(item)
            unique_rules.append(item)

    return unique_rules
