"""
备份 Service - SQLite 在线备份（sqlite3 backup API）

从 engine URL 解析库文件路径，备份到 BACKUP_DIR，保留最近 BACKUP_KEEP 份。
WAL 模式下 backup API 会合并 -wal 内容，产物是独立完整 .db 文件。
"""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)


def get_db_file_path() -> Path:
    """从 DATABASE_URL 解析 SQLite 文件路径（仅支持 sqlite:///）"""
    url = settings.DATABASE_URL
    if not url.startswith("sqlite:///"):
        raise ValueError(f"备份仅支持 SQLite，当前 DATABASE_URL 不是 sqlite:///: {url}")
    path = url[len("sqlite:///"):]
    return Path(path)


def create_backup() -> dict:
    """
    执行一次备份，返回 {backup_file, pruned}
    """
    src_path = get_db_file_path()
    if not src_path.exists():
        raise FileNotFoundError(f"数据库文件不存在: {src_path}")

    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst_path = backup_dir / f"football_{ts}.db"

    src = sqlite3.connect(str(src_path))
    dst = sqlite3.connect(str(dst_path))
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()

    # 清理超出保留份数的旧备份（按文件名时间戳排序）
    backups = sorted(backup_dir.glob("football_*.db"))
    pruned = []
    for old in backups[:-settings.BACKUP_KEEP] if settings.BACKUP_KEEP > 0 else []:
        old.unlink()
        pruned.append(old.name)

    logger.info(f"备份完成: {dst_path}（{dst_path.stat().st_size} bytes），清理 {len(pruned)} 份旧备份")
    return {"backup_file": str(dst_path), "pruned": pruned}
