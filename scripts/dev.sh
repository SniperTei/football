#!/bin/bash
# football_platform 单机版一键启动/停止：后端(:8021) + MCP server(:8022)
#
# 用法：
#   bash scripts/dev.sh start    # 后台启动后端 + MCP（日志在 logs/）
#   bash scripts/dev.sh stop     # 停止两者
#   bash scripts/dev.sh status   # 查看状态
#   bash scripts/dev.sh restart
#
# 说明：
# - 前端不用单独启动：后端直接托管 frontend-pc/dist（P5 单机形态）
#   浏览器访问 http://127.0.0.1:8021
# - 前端改了代码才需要重新构建：cd frontend-pc && npm run build
# - UI 开发热更新模式（vite :5173）不在此脚本范围，需要时单独跑
set -eo pipefail
# 注意：macOS 自带 bash 3.2 在「set -u + 同行中文字符」下会误报 unbound variable，故不开 -u

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$ROOT/logs"
mkdir -p "$LOG_DIR"

BACKEND_PORT=8021
MCP_PORT=8022

port_pid() { lsof -ti ":$1" 2>/dev/null || true; }

is_up() { [ -n "$(port_pid "$1")" ]; }

start_backend() {
    if is_up $BACKEND_PORT; then
        echo "后端已在运行 (PID $(port_pid $BACKEND_PORT))，跳过"
        return
    fi
    echo "==> 启动后端 :$BACKEND_PORT (SQLite，托管前端 dist)"
    (cd "$ROOT/backend-server" && nohup conda run -n ai_learn --no-capture-output \
        uvicorn main:app --port $BACKEND_PORT \
        >> "$LOG_DIR/backend.log" 2>&1 &)
}

start_mcp() {
    if is_up $MCP_PORT; then
        echo "MCP server 已在运行 (PID $(port_pid $MCP_PORT))，跳过"
        return
    fi
    echo "==> 启动 MCP server :$MCP_PORT"
    (cd "$ROOT/tools/football-mcp" && nohup uv run python -m src.server \
        >> "$LOG_DIR/mcp.log" 2>&1 &)
}

wait_up() {   # wait_up <port> <名称> <最长等秒>
    local port="$1" name="$2" timeout="${3:-15}"
    for _ in $(seq 1 "$timeout"); do
        is_up "$port" && { echo "$name 已就绪: http://127.0.0.1:$port"; return 0; }
        sleep 1
    done
    echo "!! $name 启动超时，请看日志: $LOG_DIR"
    return 1
}

do_start() {
    start_backend
    start_mcp
    wait_up $BACKEND_PORT "后端"
    wait_up $MCP_PORT  "MCP server"
    echo
    echo "全部就绪："
    echo "  前端+API : http://127.0.0.1:$BACKEND_PORT"
    echo "  MCP 端点 : http://127.0.0.1:$MCP_PORT/mcp"
    echo "  日志目录 : $LOG_DIR (backend.log / mcp.log)"
}

do_stop() {
    for port in $BACKEND_PORT $MCP_PORT; do
        pid="$(port_pid "$port")"
        if [ -n "$pid" ]; then
            echo "==> 停止 :$port (PID $pid)"
            kill "$pid" 2>/dev/null || true
        else
            echo ":$port 未在运行"
        fi
    done
}

do_status() {
    for entry in "$BACKEND_PORT:后端+前端" "$MCP_PORT:MCP server"; do
        port="${entry%%:*}"; name="${entry#*:}"
        if is_up "$port"; then
            echo "✔ $name  http://127.0.0.1:$port  (PID $(port_pid "$port"))"
        else
            echo "✘ $name  未运行"
        fi
    done
}

case "${1:-}" in
    start)   do_start ;;
    stop)    do_stop ;;
    restart) do_stop; sleep 1; do_start ;;
    status)  do_status ;;
    *) echo "用法: bash scripts/dev.sh {start|stop|restart|status}"; exit 1 ;;
esac
