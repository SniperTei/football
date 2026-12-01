"""
工具调用审计日志：谁在何时调了什么工具、参数、耗时、成功/失败

写入 logs/audit.log（可用 AUDIT_LOG_DIR 改目录），单机单人场景够用。
"""
import json
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

LOG_DIR = Path(os.getenv("AUDIT_LOG_DIR", "logs"))
LOG_FILE = LOG_DIR / "audit.log"

_logger = logging.getLogger("football_mcp.audit")
if not _logger.handlers:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    _handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    _handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s"))
    _logger.addHandler(_handler)
_logger.setLevel(logging.INFO)


def log_call(tool: str, args: dict, error: Exception | None = None, elapsed_ms: int = 0):
    """记录一次工具调用"""
    try:
        args_s = json.dumps(args, ensure_ascii=False)
    except (TypeError, ValueError):
        args_s = str(args)
    if len(args_s) > 200:
        args_s = args_s[:200] + "…(截断)"
    status = f"ERR {error.__class__.__name__}: {error}" if error else "ok"
    _logger.info("%s | args=%s | %dms | %s", tool, args_s, elapsed_ms, status)
