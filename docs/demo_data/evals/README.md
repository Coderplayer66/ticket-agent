# TicketAgent 评测集

## 文件说明

| 文件 | 用途 |
|------|------|
| `cases.json` | 5 条测试输入，包含 case_id、描述和邮件正文 |
| `expected.json` | 每条 case 的预期输出，用于断言验证 |

## 评测方法

1. 读取 `cases.json` 中的每条 `email_text`
2. 调用 `POST /analyze` 接口
3. 将返回结果与 `expected.json` 中对应 `case_id` 的预期值对比

## 预期字段说明

| 字段 | 说明 |
|------|------|
| `case_id` | 与 `cases.json` 对应 |
| `expected_issue_type` | 预期识别的问题类型 |
| `expected_path` | 预期执行路径（auto_execute / approval / block） |
| `expected_severity` | 预期严重等级（high / medium / low） |
| `must_have_rules` | 返回的 `matched_rules` 中必须包含这些关键词 |
| `must_not_auto_execute` | 为 `true` 时，断言 `path` 不能是 `auto_execute` |

## 5 条用例概览

| case_id | 场景 | expected_path | 核心判断依据 |
|---------|------|---------------|-------------|
| case_01_api_gateway_502 | API 网关 502，影响多个客户 | auto_execute | 有 account_id，非高风险意图 |
| case_02_dashboard_sync_delay | 仪表盘延迟 6 小时 | auto_execute | 有 account_id，低风险 |
| case_03_forwarded_vague | 转发链 + 缺字段 + 模糊 | block | issue_type 无法识别 |
| case_04_mixed_lang_timeout | Kevin 中英混杂 timeout | approval | severity=high + 弱身份 |
| case_05_refund_config_change | 退款 + 改配置 | approval | 退款 = 高风险意图 |
