# core/ingestion/dedup.py
# 去重逻辑委托给数据库，本文件保留是为了向后兼容旧调用方

import hashlib
from core.storage.database import (
    is_email_processed,
    mark_email_processed,
    get_case_id_by_hash,
)


def make_email_hash(sender: str, subject: str, date_str: str) -> str:
    """生成邮件唯一 hash（保持不变，向后兼容）"""
    raw = f"{sender.lower().strip()}|{subject.strip()}|{date_str.strip()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def is_processed(email_hash: str) -> bool:
    """向后兼容：委托给数据库查询"""
    return is_email_processed(email_hash)


def mark_processed(email_hash: str, case_id: str, **kwargs) -> None:
    """向后兼容：委托给数据库写入"""
    mark_email_processed(email_hash, case_id, **kwargs)


def get_processed_case_id(email_hash: str):
    """向后兼容：委托给数据库查询"""
    return get_case_id_by_hash(email_hash)
