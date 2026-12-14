#!/usr/bin/env python3
"""启动邮件自动轮询器."""

import os
import sys

# Insert project root so `core.*` and `api.*` are importable
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from dotenv import load_dotenv

load_dotenv(os.path.join(project_root, ".env"))

from core.ingestion.scheduler import start_scheduler

if __name__ == "__main__":
    print("=" * 55)
    print("  客服邮件自动处理 Agent 启动")
    print(f"  邮箱账户: {os.getenv('EMAIL_USER', '未配置')}")
    print(f"  IMAP 服务器: {os.getenv('EMAIL_HOST', '未配置')}")
    print(f"  轮询间隔: {os.getenv('EMAIL_POLL_INTERVAL', '300')} 秒")
    print(f"  每批最多处理: {os.getenv('EMAIL_MAX_FETCH', '10')} 封")
    print("=" * 55)

    if not os.getenv("EMAIL_USER") or not os.getenv("EMAIL_PASSWORD"):
        print("错误：请在 .env 文件里配置 EMAIL_USER 和 EMAIL_PASSWORD")
        sys.exit(1)

    start_scheduler()
