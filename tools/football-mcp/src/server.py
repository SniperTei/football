"""
football-mcp server 入口

默认 Streamable HTTP（http://MCP_HOST:MCP_PORT/mcp），传 --stdio 切换标准输入输出模式。
"""
import argparse
import os

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

mcp = FastMCP(
    "football",
    instructions=(
        "足球球队数据工具：查询球队/球员/比赛/榜单/统计，以及两步制录入比赛"
        "（先 preview_match 预览，把结果给用户确认后，再 confirm_match 落库）。"
        "球队和球员的数字 id 可先用 list_teams / search_players 查询。"
    ),
)

from .tools import query
from .tools import record

query.register(mcp)    # 只读工具
record.register(mcp)   # 录入工具（preview/confirm）


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stdio", action="store_true", help="以 stdio 模式运行（默认 streamable HTTP）")
    args = parser.parse_args()

    if args.stdio:
        mcp.run(transport="stdio")
    else:
        host = os.getenv("MCP_HOST", "127.0.0.1")
        port = int(os.getenv("MCP_PORT", "8022"))
        mcp.settings.host = host
        mcp.settings.port = port
        mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
