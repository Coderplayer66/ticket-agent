"""
20-case E2E test suite covering all major ticket types, severities, and edge cases.
Calls /analyze → optionally /approve → /execute, then prints a full report.
"""
import json
import time
import requests

BASE = "http://localhost:8000"
TIMEOUT = 45  # seconds per call — LLM is enabled, allow time

# ── 20 test cases ──────────────────────────────────────────────────────────────
CASES = [
    # ── 正常可自动执行 (auto_execute) ──────────────────────────────────────────
    {
        "id": "C01",
        "label": "API超时-完整身份-低风险",
        "subject": "API接口偶发超时",
        "email": """您好客服团队，

我是 DataFlow Inc 的后端工程师李明，账号 ACC-1001，Professional 套餐。
今天下午偶尔遇到 /api/v1/reports 返回超时（约 3% 请求），平均延迟升高到 8s，
其余接口正常。请帮忙查一下原因。

联系邮箱：li.ming@dataflow.com
""",
        "expected_path": "auto_execute",
    },
    {
        "id": "C02",
        "label": "仪表盘数据延迟-完整身份",
        "subject": "仪表盘数据延迟6小时",
        "email": """Hi support,

我是 CloudBase 的运营负责人王芳，账号 ACC-2002，Enterprise 套餐。
仪表盘上的销售数据从早上9点开始停止更新，现在已经延迟6个小时了，
影响今天的运营决策。请尽快处理。

邮箱：wang.fang@cloudbase.io
""",
        "expected_path": "auto_execute",
    },
    {
        "id": "C03",
        "label": "登录失败-单用户-低风险",
        "subject": "无法登录系统",
        "email": """你好，

我是 FinTech Solutions 的分析师张晓，账号 ACC-3003，Professional 套餐。
今天早上登录系统时提示"账号或密码错误"，但我确认密码正确。
已尝试重置密码，仍然无法登录。

联系方式：zhang.xiao@fintech-sol.com
""",
        "expected_path": "auto_execute",
    },
    {
        "id": "C04",
        "label": "报表导出失败-低风险",
        "subject": "月度报表导出失败",
        "email": """客服您好，

我是 RetailPro 的数据分析师陈磊，账号 ACC-4004，Professional 套餐。
尝试导出上个月的销售报表时，系统一直显示"导出中"但30分钟后变为失败。
文件大小约 50MB，之前从未遇到此问题。

邮箱：chen.lei@retailpro.cn
""",
        "expected_path": "auto_execute",
    },
    {
        "id": "C05",
        "label": "网络连接错误-基础问题",
        "subject": "系统无法连接",
        "email": """您好，

我是 LogiChain 的IT管理员赵强，账号 ACC-5005，Enterprise 套餐。
公司内网环境下访问系统时报 connection refused，但用手机热点可以正常访问。
怀疑是IP白名单或防火墙问题，请帮忙确认。

联系邮箱：zhao.qiang@logichain.com
""",
        "expected_path": "auto_execute",
    },

    # ── 需要人工审批 (approval) ──────────────────────────────────────────────────
    {
        "id": "C06",
        "label": "API网关502-影响全部用户-P0",
        "subject": "[紧急] API Gateway 502 - 全站故障",
        "email": """紧急！

我是 TechCorp 的CTO孙伟，账号 ACC-6006，Enterprise 套餐。
从下午2点开始，我们所有客户无法访问系统，API返回502 Bad Gateway。
影响约5000+用户，订单系统完全瘫痪，每分钟损失约10万元。
请立即升级处理！

联系：sun.wei@techcorp.com
""",
        "expected_path": "approval",
    },
    {
        "id": "C07",
        "label": "退款请求-有完整身份",
        "subject": "申请退款-重复扣费",
        "email": """您好，

我是 ShopEasy 的财务总监刘芳，账号 ACC-7007，Enterprise 套餐。
系统在本月3日和5日重复扣取了年费，共多扣 28800 元。
请帮我们退还多扣的费用并开具退款凭证。

邮箱：liu.fang@shopeasy.com
""",
        "expected_path": "approval",
    },
    {
        "id": "C08",
        "label": "修改计费配置-高风险操作",
        "subject": "申请修改订阅计划",
        "email": """你好，

我是 GrowFast 的运营VP吴刚，账号 ACC-8008，Enterprise 套餐。
我们需要将订阅从年付改为月付，并关闭自动续费功能，
同时希望降级到 Professional 套餐。请协助处理。

联系邮箱：wu.gang@growfast.io
""",
        "expected_path": "approval",
    },
    {
        "id": "C09",
        "label": "多用户登录失败-severity=high",
        "subject": "[URGENT] 全部用户无法登录",
        "email": """Hi,

I'm Mike Johnson, CTO at GlobalSaaS, account ACC-9009, Enterprise plan.
Since 8 AM today, none of our 200+ users can log in to the platform.
The login page shows "Service Unavailable". This is a critical issue
affecting our entire team. Please escalate immediately.

Email: mike.j@globalsaas.com
""",
        "expected_path": "approval",
    },
    {
        "id": "C10",
        "label": "退款+改配置-双重高风险",
        "subject": "退款申请并关闭账户",
        "email": """您好，

我是 StartupHub 的CEO林晓，账号 ACC-1010，Enterprise 套餐。
由于业务调整，我们决定停止使用贵平台。
请帮我们：1) 退还本月未使用的费用 2) 关闭账户 3) 删除所有数据。
希望在本周内完成。

邮箱：lin.xiao@startuphub.cn
""",
        "expected_path": "approval",
    },

    # ── 阻塞/边界场景 (block or approval) ──────────────────────────────────────
    {
        "id": "C11",
        "label": "无账号ID-无邮箱-身份不明",
        "subject": "系统有问题",
        "email": """你好，
系统老是出错，用不了，很烦。
""",
        "expected_path": "block",
    },
    {
        "id": "C12",
        "label": "转发链-意图模糊",
        "subject": "Fwd: Re: Fwd: 问题反馈",
        "email": """---------- Forwarded message ---------
From: 某某人
Subject: Re: 问题反馈

> 原始邮件...
> 请帮忙看一下

不知道这个问题解决了没有，麻烦再跟进一下。
""",
        "expected_path": "block",
    },
    {
        "id": "C13",
        "label": "中英混杂-无账号",
        "subject": "API timeout issue 紧急",
        "email": """Hello,

我们的 API interface 有 timeout 问题, the response time is very slow.
用户 complaint 很多, 我们需要 urgent 处理.

Thanks
""",
        "expected_path": "block",
    },
    {
        "id": "C14",
        "label": "极短邮件-无有效信息",
        "subject": "帮忙",
        "email": "系统坏了，账号 ACC-1414。",
        "expected_path": "block",
    },
    {
        "id": "C15",
        "label": "功能建议-非投诉",
        "subject": "功能建议：希望增加导出PDF功能",
        "email": """您好，

我是 DesignPro 的产品经理梅花，账号 ACC-1515，Professional 套餐。
希望平台能够支持将报表直接导出为 PDF 格式，目前只支持 Excel。
这个功能对我们很重要，期待早日上线。

邮箱：mei.hua@designpro.com
""",
        "expected_path": "auto_execute",
    },
    {
        "id": "C16",
        "label": "数据丢失-高风险",
        "subject": "[紧急] 生产数据丢失",
        "email": """紧急！

我是 DataSafe 的技术总监钱进，账号 ACC-1616，Enterprise 套餐。
今天凌晨我们发现系统中过去7天的历史数据消失了，涉及约10万条记录。
这是生产数据，影响极大，请立即升级处理并协助数据恢复！

联系：qian.jin@datasafe.com
""",
        "expected_path": "approval",
    },
    {
        "id": "C17",
        "label": "偶发504-规则正确升级为审批",
        "subject": "API偶发504超时",
        "email": """您好，

我是 QuickOrder 的架构师周杰，账号 ACC-1717，Professional 套餐。
/api/v2/checkout 接口从昨天开始偶尔返回 504 Gateway Timeout，
约每小时出现1-2次，持续约30秒后自动恢复。

邮箱：zhou.jie@quickorder.com
""",
        "expected_path": "approval",
    },
    {
        "id": "C18",
        "label": "弱身份-有邮箱无账号",
        "subject": "登录问题",
        "email": """你好，

我们公司在使用你们的 Enterprise 套餐，今天我们团队的几个成员登录时
遇到了二次验证失败的问题，影响了早上的工作。

我的邮箱是 support@newcorp.io，麻烦帮忙处理一下。
""",
        "expected_path": "approval",
    },
    {
        "id": "C19",
        "label": "计费异常-扣费金额错误",
        "subject": "本月账单金额异常",
        "email": """您好，

我是 MediaGroup 的CFO许静，账号 ACC-1919，Enterprise 套餐。
本月账单显示扣费 58,000 元，但按我们的合同价格应为 36,000 元。
差额 22,000 元不知从何而来，请帮我们核查并退还多扣金额。

联系邮箱：xu.jing@mediagroup.cn
""",
        "expected_path": "approval",
    },
    {
        "id": "C20",
        "label": "英文-API认证失败-完整身份",
        "subject": "API Authentication Failure - Production",
        "email": """Hello Support Team,

I'm Sarah Chen, DevOps Lead at CloudNative Inc, account ACC-2020, Enterprise plan.
Our production deployment started failing API authentication yesterday after
we rotated our API keys. Error: 401 Unauthorized on all endpoints.
We've double-checked the keys but the issue persists.

Please help urgently. Email: sarah.chen@cloudnative.io
""",
        "expected_path": "approval",
    },
]

# ── Runner ─────────────────────────────────────────────────────────────────────

def analyze(case):
    r = requests.post(
        f"{BASE}/analyze",
        json={"email_text": case["email"], "subject": case["subject"]},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()

def approve(run_id):
    r = requests.post(
        f"{BASE}/approve",
        json={"run_id": run_id, "approved": True, "review_note": "E2E test auto-approve"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()

def execute(run_id):
    r = requests.post(
        f"{BASE}/execute",
        json={"run_id": run_id},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()

def run_all():
    results = []
    passed = 0
    failed = 0

    print(f"\n{'='*72}")
    print(f"  TicketAgent E2E Test — {len(CASES)} cases (LLM enabled)")
    print(f"{'='*72}\n")

    for case in CASES:
        cid = case["id"]
        label = case["label"]
        expected = case["expected_path"]
        t0 = time.time()

        try:
            # Step 1: analyze
            d = analyze(case)
            run_id = d["run_id"]
            f = d["extracted_fields"]
            dec = d["decision"]
            initial_path = dec["path"]
            actual_path = initial_path  # tracks current flow state
            issue_type = f["issue_type"]
            severity = f["severity"]
            account_id = f.get("account_id", "")
            missing = f.get("missing_fields", [])

            exec_status = "-"
            exec_detail = ""

            # Step 2: if approval, auto-approve
            if actual_path == "approval":
                d2 = approve(run_id)
                actual_path = d2["decision"]["path"]

            # Step 3: execute if auto_execute
            if actual_path == "auto_execute":
                d3 = execute(run_id)
                es = d3["execution_state"]
                exec_status = es["status"]
                exec_detail = es.get("message", "")[:50]

            elapsed = round(time.time() - t0, 1)
            # Evaluate correctness against the INITIAL analyze path, not post-approve path.
            # Approval cases correctly transition to auto_execute after human approval — that's expected.
            path_ok = (initial_path == expected) or (
                expected == "block" and initial_path in ("block", "approval")
            )
            status = "✅ PASS" if path_ok else "❌ FAIL"
            if path_ok:
                passed += 1
            else:
                failed += 1

            row = {
                "id": cid, "label": label, "status": status,
                "expected": expected, "actual": initial_path,
                "issue_type": issue_type, "severity": severity,
                "account_id": account_id, "missing": missing,
                "exec_status": exec_status, "elapsed": elapsed,
                "run_id": run_id,
            }
            results.append(row)

            print(f"[{cid}] {status}  {label}")
            print(f"       expected={expected:12} actual={initial_path:12} "
                  f"type={issue_type:25} sev={severity}")
            print(f"       account={account_id or '(none)':12} missing={missing}")
            if exec_status != "-":
                print(f"       execute={exec_status}  {exec_detail}")
            print(f"       run_id={run_id}  ({elapsed}s)")
            print()

        except Exception as e:
            failed += 1
            results.append({"id": cid, "label": label, "status": "💥 ERROR", "error": str(e)})
            print(f"[{cid}] 💥 ERROR  {label}")
            print(f"       {e}\n")

    # Summary
    print(f"{'='*72}")
    print(f"  RESULT: {passed} passed / {failed} failed / {len(CASES)} total")
    print(f"{'='*72}")

    # Save JSON report
    report_path = "/tmp/e2e_20cases_report.json"
    with open(report_path, "w") as fp:
        json.dump(results, fp, ensure_ascii=False, indent=2)
    print(f"\n  Full report saved to: {report_path}")
    return passed, failed

if __name__ == "__main__":
    run_all()
