#!/usr/bin/env python3
"""Entry point to start the arq worker process."""

import os
import sys

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from dotenv import load_dotenv
load_dotenv(os.path.join(project_root, ".env"))

from arq import run_worker
from core.queue.tasks import WorkerSettings
from core.queue.worker import get_redis_settings


def main():
    redis_settings = get_redis_settings()
    WorkerSettings.redis_settings = redis_settings

    print("=" * 55)
    print("  arq Worker 启动")
    print(f"  Redis:    {os.getenv('REDIS_URL', 'redis://localhost:6379')}")
    print(f"  并发数:   {WorkerSettings.max_jobs} 个任务")
    print(f"  超时:     {WorkerSettings.job_timeout} 秒")
    print(f"  最大重试: {WorkerSettings.max_tries} 次")
    print("=" * 55)

    run_worker(WorkerSettings)


if __name__ == "__main__":
    main()
