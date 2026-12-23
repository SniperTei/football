#!/bin/bash
# 云服务器（SQLite 版）每日备份：调用后端备份端点，落 SQLite 快照 + Excel 报表
#
# 服务器上放置：项目根目录 scripts/ 下，配合 .env.server 使用
# 定时任务（每日 02:00）：
#   (crontab -l 2>/dev/null; echo "0 2 * * * cd /opt/services/football && bash scripts/server_backup.sh >> /opt/backups/football_server/backup.log 2>&1") | crontab -
set -euo pipefail

BACKEND_PORT="${BACKEND_PORT:-8031}"
BACKUP_TOKEN="${BACKUP_TOKEN:-}"
BACKUP_DIR="${BACKUP_DIR:-/opt/backups/football_server}"

if [ -z "$BACKUP_TOKEN" ]; then
    # 从 .env.server 读取（服务器上与 compose 共用）
    BACKUP_TOKEN=$(grep -E '^BACKUP_TOKEN=' .env.server 2>/dev/null | cut -d= -f2 || true)
fi
if [ -z "$BACKUP_TOKEN" ]; then
    echo "错误：BACKUP_TOKEN 未设置（环境变量或 .env.server）" >&2
    exit 1
fi

mkdir -p "$BACKUP_DIR"

echo "==> $(date '+%F %T') 调用备份端点"
curl -sf -X POST "http://127.0.0.1:${BACKEND_PORT}/api/system/backup" \
    -H "X-Local-Token: ${BACKUP_TOKEN}" > /dev/null

# 备份文件由后端写进容器的 /app/data/backups（宿主机 ./backend-server/data/backups），
# 这里拷贝一份到独立备份目录，避免与数据目录同生共死
LATEST_DB=$(ls -t backend-server/data/backups/football_*.db 2>/dev/null | head -1 || true)
if [ -z "$LATEST_DB" ]; then
    echo "错误：未找到备份产物（backend-server/data/backups/）" >&2
    exit 1
fi
cp "$LATEST_DB" "$BACKUP_DIR/"

# 清理 90 天前的旧备份
find "$BACKUP_DIR" -type f -mtime +90 -delete

echo "==> 完成，最新备份："
ls -lht "$BACKUP_DIR" | head -4
