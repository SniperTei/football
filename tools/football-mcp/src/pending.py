"""
预览确认 pending 存储（进程内字典，TTL + 惰性清理）
"""
import time
import uuid
from typing import Any, Dict

from dotenv import load_dotenv
import os

load_dotenv()

TTL = int(os.getenv("PENDING_TTL", "600"))

_pending: Dict[str, dict] = {}


def _purge_expired():
    now = time.time()
    expired = [k for k, v in _pending.items() if now - v["ts"] > v["ttl"]]
    for k in expired:
        _pending.pop(k, None)


def put(payload: Any, kind: str = "match") -> str:
    _purge_expired()
    pid = uuid.uuid4().hex[:12]
    _pending[pid] = {"kind": kind, "payload": payload, "ts": time.time(), "ttl": TTL}
    return pid


def take(pid: str) -> Any:
    """取出并删除 pending；不存在或过期返回 None"""
    _purge_expired()
    item = _pending.pop(pid, None)
    return item["payload"] if item else None
