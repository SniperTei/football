#!/bin/bash
# 云服务器（SQLite 版）备份：调用后端备份端点，落 SQLite 快照
#
# 用法：
#   bash scripts/server_backup.sh            # prd（默认：.env.server，端口 8031）
#   bash scripts/server_backup.sh dev        # dev（.env.server-dev，端口 8021）
#
# 定时任务（prd 每日 02:00，dev 每周日 03:00）：
#   0 2 * * * cd /opt/services/football && bash scripts/server_backup.sh >> /opt/backups/football_server/backup.log 2>&1
#   0 3 * * 0 cd /opt/services/football && bash scripts/server_backup.sh dev >> /opt/backups/football_dev/backup.log 2>&1
set -euo pipefail

ENV_NAME="${1:-prd}"
case "$ENV_NAME" in
    prd)
        ENV_FILE=".env.server"
        BACKEND_PORT="${BACKEND_PORT:-8031}"
        BACKUP_DIR="${BACKUP_DIR:-/opt/backups/football_server}"
        DATA_DIR="backend-server/data"
        ;;
    dev)
        ENV_FILE=".env.server-dev"
        BACKEND_PORT="${BACKEND_PORT:-8021}"
        BACKUP_DIR="${BACKUP_DIR:-/opt/backups/football_dev}"
        DATA_DIR="backend-server/data_dev"
        ;;
    *)
        echo "用法：bash scripts/server_backup.sh [dev|prd]" >&2
        exit 1
        ;;
esac

BACKUP_TOKEN="${BACKUP_TOKEN:-}"
if [ -z "$BACKUP_TOKEN" ]; then
    # 从对应 env 文件读取（服务器上与 compose 共用）
    BACKUP_TOKEN=$(grep -E '^BACKUP_TOKEN=' "$ENV_FILE" 2>/dev/null | cut -d= -f2 || true)
fi
if [ -z "$BACKUP_TOKEN" ]; then
    echo "错误：BACKUP_TOKEN 未设置（环境变量或 $ENV_FILE）" >&2
    exit 1
fi

mkdir -p "$BACKUP_DIR"

echo "==> $(date '+%F %T') [$ENV_NAME] 调用备份端点"
curl -sf -X POST "http://127.0.0.1:${BACKEND_PORT}/api/system/backup" \
    -H "X-Local-Token: ${BACKUP_TOKEN}" > /dev/null

# 备份文件由后端写进容器的 /app/data/backups（宿主机 $DATA_DIR/backups），
# 这里拷贝一份到独立备份目录，避免与数据目录同生共死
LATEST_DB=$(ls -t "$DATA_DIR"/backups/football_*.db 2>/dev/null | head -1 || true)
if [ -z "$LATEST_DB" ]; then
    echo "错误：未找到备份产物（$DATA_DIR/backups/）" >&2
    exit 1
fi
cp "$LATEST_DB" "$BACKUP_DIR/"

# 清理 90 天前的旧备份
find "$BACKUP_DIR" -type f -mtime +90 -delete

echo "==> 完成，最新备份："
ls -lht "$BACKUP_DIR" | head -4
