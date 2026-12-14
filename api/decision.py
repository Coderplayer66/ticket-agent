"""
Extraction + decision logic.

- classify_issue_type / classify_severity / extract_identity produce rule-matched values.
- decide() is a pure function of (extracted_fields, original_text). Re-run it after
  approval merges human overrides to get a fresh Decision.
- infer_rule_sources() labels every populated extracted field with source="rule".
  Approval later overrides specific keys with source="human_override".
  When an LLM extractor lands, the rule-based step will mark only its own outputs as
  "rule" and the LLM path will mark its outputs as "llm".
"""
import re
from typing import Dict, List

from core.policy.engine import PolicyEngine
from core.state.case_state import Decision, ExtractedFields, FieldSource

_policy_engine = PolicyEngine()


# ========== classification ==========

def classify_issue_type(text: str, matched_rules: List[str]) -> str:
    text_lower = text.lower()

    # 登录失败（中英文）
    login_keywords = [
        "登录", "登入", "登不进去", "无法登录", "login", "sign in", "signin",
        "cannot login", "can't login", "unable to log", "log in", "authentication",
        "二次验证", "two-factor", "2fa", "service unavailable",
    ]
    for kw in login_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"issue_type: 检测到 '{kw}' -> login_failure")
            return "login_failure"

    # 报表导出失败
    export_keywords = ["导出", "报表", "下载", "export", "download", "report", "pdf", "excel"]
    for kw in export_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"issue_type: 检测到 '{kw}' -> report_export_failure")
            return "report_export_failure"

    # 退款/计费争议（中英文）
    refund_keywords = [
        "退款", "扣费", "退费", "账单", "计费", "重复扣", "多扣",
        "refund", "billing", "invoice", "charge", "payment", "费用", "金额",
    ]
    for kw in refund_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"issue_type: 检测到 '{kw}' -> refund_request")
            return "refund_request"

    # API 超时/网关错误（中英文）
    api_keywords = [
        "api", "timeout", "504", "gateway timeout", "502", "503", "500",
        "接口", "超时", "网关", "gateway", "endpoint", "401", "403",
        "unauthorized", "forbidden", "authentication failed",
    ]
    for kw in api_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"issue_type: 检测到 '{kw}' -> api_timeout")
            return "api_timeout"

    # 网络连接错误
    network_keywords = [
        "network error", "connection refused", "无法连接", "网络",
        "connect", "dns", "ssl", "tls", "ip", "whitelist", "防火墙", "白名单",
    ]
    for kw in network_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"issue_type: 检测到 '{kw}' -> network_error")
            return "network_error"

    # 仪表盘/数据问题
    dashboard_keywords = [
        "dashboard", "仪表盘", "面板", "数据看板", "图表不显示",
        "数据延迟", "数据丢失", "数据消失", "data loss", "data missing",
        "历史数据", "记录消失", "数据不更新",
    ]
    for kw in dashboard_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"issue_type: 检测到 '{kw}' -> dashboard_issue")
            return "dashboard_issue"

    matched_rules.append("issue_type: 无匹配 -> unknown")
    return "unknown"


def classify_severity(text: str, matched_rules: List[str]) -> str:
    text_lower = text.lower()

    high_keywords = [
        "影响订单", "无法使用", "全部用户", "系统不可用",
        "urgent", "紧急", "p0", "critical",
        "timeout", "504", "gateway timeout", "502",
        "office waiting", "团队等待", "合伙人", "cfo",
    ]
    for kw in high_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"severity: 检测到 '{kw}' -> high")
            return "high"

    medium_keywords = [
        "持续两小时", "多人受影响", "部分用户",
        "medium", "p1", "重要功能", "周一上午", "周报",
    ]
    for kw in medium_keywords:
        if kw in text_lower or kw in text:
            matched_rules.append(f"severity: 检测到 '{kw}' -> medium")
            return "medium"

    matched_rules.append("severity: 无匹配 -> low")
    return "low"


def extract_identity(text: str, matched_rules: List[str]) -> dict:
    result = {
        "account_id": "",
        "email": "",
        "domain": "",
        "company_name": "",
        "plan": "",
        "customer_name": "",
    }

    acc_match = re.search(r"ACC-\d+", text)
    if acc_match:
        result["account_id"] = acc_match.group(0)
        matched_rules.append(f"extract: 匹配到 account_id={result['account_id']}")

    email_match = re.search(r"[\w.-]+@[\w.-]+\.[a-zA-Z]{2,}", text)
    if email_match:
        result["email"] = email_match.group(0)
        matched_rules.append(f"extract: 匹配到 email={result['email']}")
        result["domain"] = result["email"].split("@")[1]
        matched_rules.append(f"extract: 匹配到 domain={result['domain']}")

    company_patterns = [
        r"我是([^，,。]+?)(?:的|公司)",
        r"公司名[称]?[：:]\s*([^\n，,。]+)",
        r"company\s*name[：:]\s*([^\n，,。]+)",
        r"(?:from|来自)\s+([^\n，,。]+?)(?:公司|集团|科技|咨询)",
    ]
    for pattern in company_patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result["company_name"] = m.group(1).strip()
            matched_rules.append(f"extract: 匹配到公司名={result['company_name']}")
            break

    plan_match = re.search(r"(Enterprise|Professional|旗舰版|企业版|专业版)\s*(plan|套餐)?", text, re.IGNORECASE)
    if plan_match:
        result["plan"] = plan_match.group(1)
        matched_rules.append(f"extract: 匹配到 plan={result['plan']}")

    name_match = re.search(r"我是([^，,。]{2,20}?)[，,。]", text)
    if name_match:
        result["customer_name"] = name_match.group(1).strip()
        matched_rules.append(f"extract: 匹配到 customer_name={result['customer_name']}")

    return result


def has_weak_identity(fields: ExtractedFields) -> bool:
    return bool(fields.email or fields.domain or fields.company_name or fields.plan)


_PRODUCT_AREA_MAP = {
    "login_failure": "登录认证",
    "report_export_failure": "仪表盘",
    "refund_request": "计费结算",
    "api_timeout": "API网关",
    "network_error": "API网关",
    "dashboard_issue": "仪表盘",
    "unknown": "未知",
}


def product_area_for(issue_type: str) -> str:
    return _PRODUCT_AREA_MAP.get(issue_type, "未知")


# Fields whose provenance we track. product_area is derived from issue_type so
# it shares issue_type's source.
_TRACKED_FIELDS = (
    "issue_type",
    "severity",
    "product_area",
    "account_id",
    "email",
    "domain",
    "company_name",
    "plan",
    "customer_name",
)


def infer_rule_sources(fields: ExtractedFields) -> Dict[str, FieldSource]:
    """
    Label each tracked field with its provenance after a rule-based extraction pass.
    Non-empty / non-default fields are "rule"; empty fields are "unset".

    When the LLM extractor lands, it will write its own sources ("llm") for the
    fields it owns and this helper will only fill in the rule-derived ones.
    """
    sources: Dict[str, FieldSource] = {}
    for name in _TRACKED_FIELDS:
        value = getattr(fields, name, "")
        if name == "issue_type":
            sources[name] = "rule" if value and value != "unknown" else "unset"
        elif name == "severity":
            sources[name] = "rule"  # severity always produced by rules (defaults to 'low' explicitly)
        elif name == "product_area":
            sources[name] = "rule" if value and value != "未知" else "unset"
        else:
            sources[name] = "rule" if value else "unset"
    return sources


# ========== decision (replayable) ==========

def decide(fields: ExtractedFields, original_text: str) -> Decision:
    """
    Pure function: given extracted_fields + the original email text, compute a Decision.
    Delegates to PolicyEngine for routing / risk / approval rules.
    Does not mutate `fields`. Returns a new Decision each call.
    """
    decision_rules: List[str] = []

    # --- severity via policy engine ---
    sev = _policy_engine.determine_severity(fields, original_text)
    if sev != fields.severity:
        # policy engine may upgrade severity; record it
        decision_rules.append(f"severity_policy: upgraded {fields.severity} -> {sev}")

    # --- risk via policy engine ---
    risk_level = _policy_engine.assess_risk(fields, original_text)

    # --- routing via policy engine ---
    routing = _policy_engine.determine_routing(fields, original_text)

    # --- approval detail via policy engine ---
    approval = _policy_engine.check_approval(fields, original_text)

    # Build high_risk flag from risk level for backward compatibility
    is_high_risk = risk_level == "高"
    high_risk_reasons: List[str] = []
    if fields.issue_type == "refund_request":
        high_risk_reasons.append("涉及退款请求")
        decision_rules.append("high_risk: 检测到退款意图")
    if fields.severity == "high":
        high_risk_reasons.append("severity=high")
        decision_rules.append("high_risk: severity=high")
    risky_keywords = ["关闭工单", "恢复配置", "修改配置", "关掉", "关闭自动续费"]
    for kw in risky_keywords:
        if kw in original_text:
            high_risk_reasons.append(f"检测到高风险关键词：{kw}")
            decision_rules.append(f"high_risk: 检测到关键词'{kw}'")

    # Build path-decision audit strings from policy engine result
    decision_rules.append(f"path_decision: {routing.matched_rule} -> {routing.path}")
    if approval.matched_rule:
        decision_rules.append(f"approval_policy: {approval.matched_rule}")

    # Derive should_auto_execute from routing path
    should_auto_execute = routing.path == "auto_execute"
    approval_required = routing.path == "approval"

    return Decision(
        path=routing.path,
        recommended_action=routing.recommended_action,
        risk_level=routing.risk_level,
        reason=routing.reason,
        approval_required=approval_required,
        should_auto_execute=should_auto_execute,
        is_high_risk=is_high_risk,
        high_risk_reasons=high_risk_reasons,
        decision_rules=decision_rules,
        matched_rules=list(fields.classification_rules) + decision_rules,
        routing={
            "matched_rule": routing.matched_rule,
            "risk_level": risk_level,
            "approval_matched_rule": approval.matched_rule,
            "required_reviewers": approval.required_reviewers,
        },
    )


def compute_missing_fields(fields: ExtractedFields, original_text: str) -> List[str]:
    missing: List[str] = []
    if not fields.customer_name:
        missing.append("customer_name")
    if not fields.account_id:
        missing.append("account_id")
    if not fields.email:
        missing.append("email")
    if len(original_text) < 50:
        missing.append("issue_detail")
    return missing
