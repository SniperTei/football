"""
football-mcp server 入口

默认 Streamable HTTP（http://MCP_HOST:MCP_PORT/mcp），传 --stdio 切换标准输入输出模式。
"""
import argparse
import os
import time

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from . import audit

load_dotenv()

mcp = FastMCP(
    "football",
    instructions=(
        "足球球队数据工具：查询球队/球员/比赛/榜单/统计，以及两步制录入比赛"
        "（先 preview_match 预览，把结果给用户确认后，再 confirm_match 落库）。"
        "还支持比赛报名：publish_match_notice 发预告，signup_players/cancel_signup 代报/取消，"
        "signup_stats 看爽约率；录入比赛时可传 notice_id 按报名名单预填出勤名单。"
        "球队和球员的数字 id 可先用 list_teams / search_players 查询。"
    ),
)

from .tools import query
from .tools import record
from .tools import signup

query.register(mcp)    # 只读工具
record.register(mcp)   # 录入工具（preview/confirm）
signup.register(mcp)   # 报名工具（预告/代报/取消/统计）

# 审计：包一层工具调用入口，记录每次调用的参数/耗时/成败（写入 logs/audit.log）
# 注意：FastMCP 构造时已把 self.call_tool 绑定给 lowlevel server，patch 实例方法无效；
# 但两条调用路径（HTTP 请求 / 直接调 mcp.call_tool）都经过 _tool_manager.call_tool
_tm_call_tool = mcp._tool_manager.call_tool


async def _audited_call_tool(name, arguments, *call_args, **call_kwargs):
    t0 = time.perf_counter()
    try:
        result = await _tm_call_tool(name, arguments, *call_args, **call_kwargs)
        audit.log_call(name, arguments, None, int((time.perf_counter() - t0) * 1000))
        return result
    except Exception as e:
        audit.log_call(name, arguments, e, int((time.perf_counter() - t0) * 1000))
        raise


mcp._tool_manager.call_tool = _audited_call_tool


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stdio", action="store_true", help="以 stdio 模式运行（默认 streamable HTTP）")
    args = parser.parse_args()

    if args.stdio:
        audit.log_call("__server__", {"mode": "stdio"})
        mcp.run(transport="stdio")
    else:
        host = os.getenv("MCP_HOST", "127.0.0.1")
        port = int(os.getenv("MCP_PORT", "8022"))
        mcp.settings.host = host
        mcp.settings.port = port
        audit.log_call("__server__", {"mode": "streamable-http", "host": host, "port": port})
        mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
