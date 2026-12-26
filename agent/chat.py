"""
football_platform 简化版 CLI agent

最小 tool-calling 循环：
  DeepSeek（OpenAI 兼容协议）←→ 本文件 ←→ football-mcp server（:8022/mcp）

前置条件：
  1. 主服务已启动（bash scripts/dev.sh start）
  2. agent/.env 里配好 AI_API_KEY

用法（agent/ 目录下）：
  uv run python chat.py
"""
import asyncio
import json
import os
import sys
from contextlib import AsyncExitStack

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from openai import AsyncOpenAI

load_dotenv()

MCP_URL = os.getenv("FOOTBALL_MCP_URL", "http://127.0.0.1:8022/mcp")
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
AI_MODEL = os.getenv("AI_MODEL", "deepseek-chat")
AI_API_KEY = os.getenv("AI_API_KEY", "")

# !! 保持同步：与 backend-server/app/service/chat_service.py 的 SYSTEM_PROMPT 完全一致，改动必须双向同步 !!
SYSTEM_PROMPT = (
    "你是足球队数据助手，通过提供的工具查询和录入球队数据。\n"
    "规则：\n"
    "1. 录入比赛必须两步：先调 preview_match，把预览全文原样展示给用户——"
    "必须完整列出最终出勤名单及每人的进球/助攻（仅出勤的也要列），逐项请用户核对；"
    "用户明确同意后才能调 confirm_match 落库。用户对任何球员名或数字有异议时，"
    "禁止调 confirm_match，修正后重新 preview_match。\n"
    "2. 查询类问题直接调对应工具，答案基于工具返回的数据，不要编造数字。\n"
    "3. 我方球队固定是用户的主队（preview_match 工具内置处理），不要问用户。\n"
    "4. 对手不存在、球员名不确定都不是问题——preview_match 会自动处理并在预览里标注"
    "（不存在的对手确认后自动创建，找不到/重名的球员会在预览里列出），"
    "信息够就立刻 preview，把需要澄清的点放进预览一起展示，不要单独追问。\n"
    "5. 录入比赛时统计出勤：preview_match 的 players 是出场名单，"
    "所有出场的球员都要列出，只出勤没进球的 goals/assists 省略即可；"
    "用户没说清出场名单时，先问一句「哪些人出场了？」再预览。\n"
    "6. 报名流程：用户说「发预告」时调 publish_match_notice；球员报名是用户贴名单，"
    "整批调 signup_players（多个名字一次提交），报错时把错误信息（如找不到的姓名）"
    "原样转述给用户，修正后重新提交；用户说「XX 不去了/没来」时调 cancel_signup；"
    "「看看谁报名了」用 list_signups，「看看爽约情况」用 signup_stats。"
    "报名名单有错别字也会报名成功但带警告，要向用户核对确认。\n"
    "7. 录入比赛时若存在该场报名预告，必须给 preview_match 传对应 notice_id，"
    "出勤名单会按报名名单自动预填，用户只需补充或修正；爽约球员（报名没来）"
    "先用 cancel_signup 从预告移除再 preview；预览后的确认流程与普通录入完全一致。\n"
    "8. 用简洁的中文回复。"
)


async def mcp_to_openai_tools(session: ClientSession) -> list[dict]:
    """把 MCP 工具列表转成 OpenAI function-calling 格式"""
    tools = await session.list_tools()
    openai_tools = []
    for t in tools.tools:
        params = t.inputSchema or {"type": "object", "properties": {}}
        openai_tools.append({
            "type": "function",
            "function": {"name": t.name, "description": t.description or "", "parameters": params},
        })
    return openai_tools


async def call_mcp_tool(session: ClientSession, name: str, args: dict) -> str:
    """调 MCP 工具，把文本内容拼成字符串"""
    result = await session.call_tool(name, args)
    parts = []
    for block in result.content:
        if hasattr(block, "text"):
            parts.append(block.text)
    return "\n".join(parts) or "(工具无返回)"


async def chat_loop():
    if not AI_API_KEY:
        sys.exit("错误：agent/.env 里没有配置 AI_API_KEY")

    llm = AsyncOpenAI(api_key=AI_API_KEY, base_url=AI_BASE_URL)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    async with AsyncExitStack() as stack:
        read, write, _ = await stack.enter_async_context(
            streamablehttp_client(MCP_URL)
        )
        session = await stack.enter_async_context(ClientSession(read, write))
        await session.initialize()

        tools = await mcp_to_openai_tools(session)
        print(f"已连接 MCP server（{MCP_URL}），可用工具：{', '.join(t['function']['name'] for t in tools)}")
        print("输入问题开始对话（/reset 清空会话，/exit 退出）\n")

        while True:
            try:
                user_text = input("你> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not user_text:
                continue
            if user_text == "/exit":
                break
            if user_text == "/reset":
                messages = [{"role": "system", "content": SYSTEM_PROMPT}]
                print("（会话已清空）\n")
                continue

            messages.append({"role": "user", "content": user_text})

            # 单轮内循环：LLM 可能连续请求多个工具，直到给出最终回答
            while True:
                resp = await llm.chat.completions.create(
                    model=AI_MODEL, messages=messages, tools=tools
                )
                msg = resp.choices[0].message

                if not msg.tool_calls:
                    print(f"\n助手> {msg.content}\n")
                    messages.append({"role": "assistant", "content": msg.content})
                    break

                messages.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
                })
                for tc in msg.tool_calls:
                    try:
                        args = json.loads(tc.function.arguments or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    print(f"  ⚙ 调用工具 {tc.function.name}({json.dumps(args, ensure_ascii=False)})")
                    try:
                        result = await call_mcp_tool(session, tc.function.name, args)
                    except Exception as e:
                        result = f"工具调用失败：{e}"
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })


if __name__ == "__main__":
    asyncio.run(chat_loop())
