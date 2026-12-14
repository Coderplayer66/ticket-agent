# 路由规则 (Routing Rules)

## 路径定义

### auto_execute（自动执行）
信息完整、风险低、动作安全，Agent 可直接执行后续动作。

### approval（人工审批）
存在业务风险或高风险动作，Agent 可建议动作但不能自动执行，需提交人工审批。

### block（阻塞）
关键信息不足或无法安全判断，系统必须停止并请求补充信息。

---

## 路由决策表

| 条件 | 路径 | 说明 |
|------|------|------|
| issue_type = unknown | block | 无法识别问题类型 |
| 缺少 account_id 且无法识别客户 | block | 无法关联客户 |
| 文本过短（< 20 字） | block | 信息不足 |
| issue_type = refund_request | approval | 涉及退款 |
| 文本含"关闭工单""恢复配置""修改配置" | approval | 高风险动作 |
| severity = P0-紧急 或 high | approval | 严重影响 |
| issue_type 已知 + 客户可识别 + 无风险 | auto_execute | 安全执行 |

## 优先级
block > approval > auto_execute

- 先检查 block 条件，满足任一即 block
- 再检查 approval 条件，满足任一即 approval
- 最后才允许 auto_execute

## 与 recommended_action 的映射

| 路径 | recommended_action |
|------|-------------------|
| auto_execute | create_ticket + notify_team |
| approval | review_and_confirm |
| block | request_more_info |
