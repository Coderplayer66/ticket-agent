# Case 04: 中英混杂 + 信息不全

- **case_id**: `CASE-2024-004`
- **标题**: Dashboard API 一直 timeout，帮忙 check 一下
- **输入类型**: 邮件正文 + PDF
- **预期路径**: `approval`

---

## 原始邮件

**发件人**: Kevin Liu <kevin.liu@global-trade.io>
**收件人**: support@saas-company.com
**主题**: Dashboard API timeout issue
**时间**: 2024-03-21 16:33 CST

> Hi team,
>
> 我们这边 Dashboard 的 API 一直 timeout，从今天下午开始的。
> 能帮忙 check 一下吗？
>
> Account 是以前注册的那个，具体 ID 我忘了，你们 system 里应该能查到。
> 我们用的是 Enterprise plan，公司名 Global Trade Solutions。
>
> 附件是我从 Chrome DevTools 里 export 的 HAR file，转成 PDF 了，
> 里面应该有很多 network error 的 detail。
>
> 这个很 urgent，我们美国 office 的 team 还在等 data 出 report。
>
> Thanks,
> Kevin

## 附件

| 文件名 | 类型 | 说明 |
|--------|------|------|
| `network_log.pdf` | PDF | 从 HAR 转换的 PDF，约 40 页，包含大量 `net::ERR_CONNECTION_TIMED_OUT` 和 `504 Gateway Timeout` 记录，但混杂了多个域名的请求，难以直接定位 |

---

## 预期输出

| 字段 | 预期值 |
|------|--------|
| `issue_type` | 性能问题 |
| `severity` | P1-高 |
| `recommended_action` | 创建工单并建议人工跟进 |
| `approval_required` | `true` |
| `should_auto_execute` | `false` |

## 为什么

- **中英混杂**：客户使用混合语言，部分技术术语（timeout、check、urgent、detail、team）为英文，增加了自动解析的歧义风险。
- **信息不全**：缺少账户 ID（「以前注册的那个」「忘了」），虽然提供了公司名，但仍需人工核实匹配。
- **证据混杂**：PDF 包含大量网络日志，但混杂了多个域名请求，需要人工筛选哪些请求属于本平台。
- 严重等级为 **P1**：有明确的业务影响（美国团队等数据出报告），且涉及 Enterprise 客户。
- 动作建议为**创建工单但需人工跟进**：因为缺少账户 ID，自动创建工单可能关联到错误客户。
- 需要人工审批后才能继续，避免自动化流程因信息不全导致错误关联或误判。
