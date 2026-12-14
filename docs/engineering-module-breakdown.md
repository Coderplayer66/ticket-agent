# TicketAgent 研发模块拆解

> 版本：V1.0  
> 更新时间：2026-04-21  
> 目标：将产品功能架构拆成前端、后端、服务模块和可开发任务，并标记本轮已完成内容。

---

## 1. 拆解原则

- 以完整业务闭环拆模块，而不是只按代码目录拆。
- 每个模块都要有明确输入、输出、依赖和验收口径。
- 优先完成最小可运行闭环：`低风险 case -> 自动回复 -> 工单执行 -> 审计留痕`

---

## 2. 系统模块总览

### 2.1 前端模块

1. 收件与分析工作台
2. 审批与人工接管
3. 自动回复展示层
4. 知识库管理台
5. Dashboard 数据看板
6. Agent Settings / System Profile

### 2.2 后端 API 模块

1. Analyze API
2. Execute API
3. Approve API
4. Logs / Runs / Stats API
5. System Profile API

### 2.3 服务模块

1. 输入摄入服务
2. 字段提取服务
3. 决策服务
4. Action Plan 服务
5. 自动回复服务
6. 执行编排服务
7. 审计服务
8. 知识检索服务
9. 策略引擎服务

### 2.4 平台与支撑模块

1. 状态模型与持久化
2. Adapter 适配层
3. 队列与异步 worker
4. 测试与评测
5. 文档与产品资产

---

## 3. 前端模块拆解

### 3.1 收件与分析工作台

#### 责任

- 展示分析结果
- 展示字段提取与路径判断
- 展示执行结果与日志

#### 主要文件

- `web/app/page.tsx`

#### 可开发任务

- 展示结构化提取字段
- 展示决策路径与风险等级
- 展示执行结果
- 展示规则命中
- 展示审计日志

#### 本轮完成

- 接入自动回复展示卡片
- 展示回复模式、置信度、回复正文、知识来源
- 展示执行后的 `reply_id`

### 3.2 审批与人工接管

#### 责任

- 补字段
- 人工审批 / 驳回
- 反馈审批结果

#### 主要文件

- `web/app/page.tsx`

#### 后续任务

- 根据 blocker 类型渲染更细的 remediation 组件
- 将审批页独立成 Approval Queue

### 3.3 Agent Settings / System Profile

#### 责任

- 展示系统当前运行姿态
- 展示 execution mode、LLM 模式、安全护栏

#### 主要文件

- `web/app/settings/page.tsx`
- `web/lib/api/client.ts`

#### 本轮已完成

- Settings 页升级为真实系统画像页面
- 接入 `/system-profile`

---

## 4. 后端 API 模块拆解

### 4.1 Analyze API

#### 责任

- 接收原始邮件
- 触发提取、决策、计划、自动回复草拟
- 返回完整 case state

#### 主要文件

- `api/main.py`
- `api/case_service.py`

#### 本轮完成

- 将 `reply_draft` 纳入 analyze 响应
- 将自动回复事件写入审计链

### 4.2 Execute API

#### 责任

- 按 Action Plan 执行动作
- 控制执行模式
- 返回执行结果

#### 主要文件

- `api/case_service.py`

#### 本轮完成

- 支持 `send_customer_reply`
- 执行结果新增 `reply_id`

### 4.3 System Profile API

#### 责任

- 对外暴露 agent 当前运行模式和系统姿态

#### 主要文件

- `api/system_profile.py`
- `api/main.py`

#### 本轮已完成

- 新增 `/system-profile`

---

## 5. 服务模块拆解

### 5.1 输入摄入服务

#### 主要文件

- `core/ingestion/*`
- `core/queue/tasks.py`

#### 任务

- Outlook / 企业邮箱抓取
- 附件重建
- 去重
- 投递到 analyze / execute 流程

### 5.2 字段提取服务

#### 主要文件

- `api/field_builder.py`
- `api/decision.py`
- `core/extraction/*`

#### 任务

- 规则提取
- LLM 提取
- 字段融合
- 来源标注

### 5.3 决策服务

#### 主要文件

- `api/decision.py`
- `core/policy/engine.py`

#### 任务

- 风险评估
- 路径判断
- 审批判断
- blocker 生成

### 5.4 Action Plan 服务

#### 主要文件

- `api/action_planner.py`

#### 任务

- 计划生成
- 执行前提定义
- 步骤依赖关系管理

#### 本轮完成

- 低风险自动回复时自动增加 `send_customer_reply` 步骤

### 5.5 自动回复服务

#### 目标

针对低风险 case，基于本地知识库和上下文自动生成客户回复，并决定是否允许自动发送。

#### 主要文件

- `api/reply_drafter.py`
- `api/case_service.py`
- `core/state/case_state.py`

#### 本轮完成

- 新增 `ReplyDraft` 数据模型
- 新增自动回复草拟服务
- 支持 `rag_reply / draft_for_human`
- 将回复建议接入 analyze 结果
- 将回复动作纳入执行计划

#### 后续任务

- 接入真实 LLM 回复生成
- 支持多语言回复
- 支持回复模板配置
- 支持敏感表达审查

### 5.6 执行编排服务

#### 主要文件

- `api/case_service.py`
- `core/adapters/*`

#### 本轮完成

- 新增 `send_customer_reply` mock 执行动作

### 5.7 知识检索服务

#### 主要文件

- `api/kb_retriever.py`

#### 任务

- 关键词规则命中
- KB 文件引用
- 回复依据检索

#### 本轮完成

- 自动回复服务复用 KB 结果构建回复来源

---

## 6. 数据模型拆解

### 6.1 CaseState 新增/关键字段

- `decision`
- `reply_draft`
- `approval_state`
- `execution_state`

### 6.2 ExecutionState 新增字段

- `reply_id`

### 6.3 ActionPlan 增强字段

- `plan_type`
- `expected_outcome`
- `human_checkpoints`

---

## 7. 任务清单与状态

### 7.1 本轮已完成任务

- [x] 输出产品研发模块拆解文档
- [x] 新增自动回复服务模块
- [x] 新增 `ReplyDraft` 状态模型
- [x] Analyze 链路接入回复草稿
- [x] Action Plan 接入 `send_customer_reply`
- [x] MockAdapter 支持回复发送动作
- [x] Execute 结果新增 `reply_id`
- [x] 前端详情页展示自动回复
- [x] Settings 维持 System Profile 方案
- [x] 补充适配器与 ActionPlan 相关测试
- [x] `/analyze` 同时兼容 JSON 与表单请求
- [x] 自动回复服务独立测试用例
- [x] 客户回复动作拆分为独立 Reply Adapter
- [x] 自动回复安全审查模块
- [x] Reply Adapter 配置与可替换结构
- [x] 回复安全审查规则外置到策略配置
- [x] SMTP 风格 Reply Adapter 骨架
- [x] Settings 页运行时可编辑配置

### 7.2 下一批建议任务

- [ ] 将 analyze 页升级为支持附件上传的统一请求封装
- [ ] 接入真实邮件发送通道
- [ ] 将审批队列页面独立出来
- [ ] 为真实回复通道补充 API Provider 适配器实现

---

## 8. 建议实施顺序

### Phase A：闭环能力

1. 自动回复草拟
2. 回复动作纳入执行计划
3. 前端展示回复结果

### Phase B：稳定性

1. 自动回复单测
2. 分析页请求协议统一
3. 回复发送适配器独立化

### Phase C：平台化

1. 真实 RAG / LLM 回复
2. 回复安全审查
3. 审批队列与运营报表

---

## 9. 一句话总结

本次研发拆解以“低风险自动回复”作为新增核心业务，将 TicketAgent 从“内部处理 Agent”推进为“对客户也能形成闭环响应的 Agent 产品”。
