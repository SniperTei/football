#!/bin/bash
# 从云服务器拉取 football_platform 的每周备份（pg dump + Excel 报表）
#
# 用法：
#   bash scripts/pull_prod_backup.sh            # 增量拉取全部备份
#   bash scripts/pull_prod_backup.sh 2026-11-26 # 只拉文件名含该日期的
#
# 服务器端路径见 crontab：每周四 02:00 由 /opt/services/football/scripts/backup_db.sh 生成
set -euo pipefail

HOST="root@115.191.30.167"
REMOTE_DIR="/opt/backups/football_platform"
LOCAL_DIR="$(cd "$(dirname "$0")/.." && pwd)/backups"   # 仓库根目录下的 backups/（gitignore 掉）

PATTERN="${1:-}"

mkdir -p "$LOCAL_DIR"

# 拼接远端路径：传了日期参数就只拉匹配文件
SRC="$HOST:$REMOTE_DIR/"
if [ -n "$PATTERN" ]; then
    SRC="$HOST:$REMOTE_DIR/*${PATTERN}*"
fi

echo "==> 远端最近 5 份备份："
ssh "$HOST" "ls -lht $REMOTE_DIR | head -6" || {
    echo "!! 连不上服务器，检查网络/密码/key"
    exit 1
}

echo
echo "==> 开始拉取到 $LOCAL_DIR ..."
# --ignore-existing：本地已有同名文件不重拉（增量）
# 不加 --delete：本地保留远端已清理的旧快照
rsync -avz --partial --ignore-existing "$SRC" "$LOCAL_DIR/"

echo
echo "==> 本地备份目录现状："
ls -lht "$LOCAL_DIR" | head -8
echo
echo "完成。恢复方法见 docs/MCP部署_Windows.md 同级的部署文档，或："
echo "  gunzip -c <dump>.sql.gz | psql 临时库名   # 恢复 PG dump 到本机 PostgreSQL"
