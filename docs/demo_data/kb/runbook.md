# 运维手册 (Runbook)

## 系统简介
TicketAgent 是可审计的多模态工单执行 Agent，用于自动处理 B2B SaaS 客户故障工单。

## 快速启动

### 后端 (FastAPI)
```bash
cd api
source .venv/bin/activate
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 前端 (Next.js)
```bash
cd web
npm run dev
```

## 常用测试

### 健康检查
```bash
curl http://127.0.0.1:8000/health
```

### 分析接口测试
```bash
curl -X POST http://127.0.0.1:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{"email_text": "登录失败，请处理"}'
```

## 故障排查

| 现象 | 排查步骤 |
|------|---------|
| 前端无法连接后端 | 检查 CORS 配置；确认后端端口 8000 已启动 |
| 返回 path=block | 检查 email_text 是否过短或缺少关键词 |
| 返回 path=approval | 检查是否触发了退款/配置修改等高风险关键词 |
| 分析结果为空 | 确认 email_text 已正确传入，非空字符串 |

## 规则调整
- issue_type 关键词：`docs/demo_data/kb/severity_rules.md`
- 审批策略：`docs/demo_data/kb/approval_policy.md`
- 路由逻辑：`docs/demo_data/kb/routing_rules.md`

## 注意事项
- 当前为 MVP 阶段，规则基于简单关键词匹配
- 所有动作默认记录审计日志
- 生产环境接入 LLM 前，建议先完成规则库的全面测试
