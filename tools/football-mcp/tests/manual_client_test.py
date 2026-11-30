"""手动冒烟测试：连 8022 的 football MCP server，逐个调用工具"""
import asyncio
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

URL = "http://127.0.0.1:8022/mcp"


async def main():
    async with streamablehttp_client(URL) as (read, write, _):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = await s.list_tools()
            print("TOOLS:", [t.name for t in tools.tools])

            calls = [
                ("list_teams", {"keyword": "梅州"}),
                ("list_teams", {}),
                ("search_players", {"team_id": 1, "keyword": "洗"}),
                ("recent_matches", {"team_id": 1, "limit": 3}),
                ("top_scorers", {}),
                ("top_assists", {"team_id": 1}),
                ("team_stats", {"team_id": 1}),
                ("head_to_head", {"team_id": 1, "opponent_name": "STCY"}),
                ("head_to_head", {"team_id": 1, "opponent_name": "不存在的队XYZ"}),
            ]
            for name, args in calls:
                res = await s.call_tool(name, args)
                text = res.content[0].text if res.content else ""
                print(f"\n--- {name}({args}) ---")
                print(text[:220])

            # 录入两步制（preview 生成后不 confirm，避免污染数据；单独 confirm 过期路径）
            res = await s.call_tool("preview_match", {
                "date": "2026-11-30", "opponent_name": "MCP预览测试队",
                "score_for": 2, "score_against": 1,
                "players": [{"name": "洗衣服", "goals": 1, "assists": 1}, {"name": "不存在的人", "goals": 0}],
            })
            print("\n--- preview_match (含缺失球员) ---")
            print(res.content[0].text)

            res = await s.call_tool("preview_match", {
                "date": "2026-11-30", "opponent_name": "MCP预览测试队",
                "score_for": 2, "score_against": 1,
                "players": [{"name": "洗衣服", "goals": 2, "assists": 0}],
            })
            print("\n--- preview_match (正常) ---")
            print(res.content[0].text)

            res = await s.call_tool("confirm_match", {"pending_id": "deadbeef0000"})
            print("\n--- confirm_match (过期id) ---")
            print(res.content[0].text)

asyncio.run(main())
