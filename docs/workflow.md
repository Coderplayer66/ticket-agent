# TicketAgent 工作流（MVP）

## 1. ingest_input

接收客户邮件，提取正文、截图、PDF 附件，统一转换为可处理的文本与图像格式，并记录原始来源与时间戳。

## 2. extract_fields

解析邮件与附件内容，填充 schema 中的核心字段（customer_name、account_id、issue_type、severity、issue_summary、evidence_summary、missing_fields）。

## 3. retrieve_rules

根据 issue_type 与 product_area 查询预设规则库，获取该场景下的标准处理动作列表、风险判定基准与审批要求。

## 4. decide_action

结合提取的字段与规则，输出 recommended_action、risk_level、approval_required 与 should_auto_execute，并给出决策理由。

## 5. risk_gate

检查 approval_required 与 should_auto_execute：若为自动执行，直接进入下一步；若需审批或信息不足，则阻塞并生成待办或追问清单。

## 6. execute_and_audit

执行被允许的动作（创建工单、发内部通知），或提交人工审批请求；无论执行与否，均写入审计日志，包含输入摘要、决策链、动作结果与人工审批节点。

---

## 流程图

```
ingest_input
    │
    ▼
extract_fields
    │
    ▼
retrieve_rules
    │
    ▼
decide_action
    │
    ▼
risk_gate
    │
    ├─ auto_execute ──► execute_and_audit ──► 结束
    │
    ├─ approval ─────► 提交人工审批 ──► execute_and_audit ──► 结束
    │
    └─ block ────────► 生成追问清单 ──► 等待补充 ──► 回到 ingest_input
```
