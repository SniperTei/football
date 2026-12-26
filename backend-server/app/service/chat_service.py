"""
AI 助手对话服务：DeepSeek tool-calling 循环（后端版）

由 agent/chat.py 的 CLI 循环移植而来，经 SSE 推送事件给前端。
注意：SYSTEM_PROMPT 与 agent/chat.py 各维护一份，两处顶部有「保持同步」注释，
修改任一处必须同步另一处。
"""
import asyncio
import json
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator, Callable

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from openai import AsyncOpenAI

from app.core.config import settings

# !! 保持同步：与 agent/chat.py 的 SYSTEM_PROMPT 完全一致，改动必须双向同步 !!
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

# 与 agent/.env 对齐（settings 默认值是世界杯模块的智谱配置）
AI_BASE_URL = "https://api.deepseek.com"
AI_MODEL = "deepseek-chat"

LLM_TIMEOUT = 60        # LLM 单次调用超时（秒）
ROUND_TIMEOUT = 120     # 整轮（一条用户消息）超时（秒）
MAX_TOOL_ITERATIONS = 15  # 单轮最多工具迭代次数


@dataclass
class ChatEvent:
    """SSE 事件：event ∈ tool_call / answer / error"""
    event: str
    data: dict


async def mcp_to_openai_tools(session: ClientSession) -> list:
    """把 MCP 工具列表转成 OpenAI function-calling 格式（移植自 agent/chat.py）"""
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
    """调 MCP 工具，把文本内容拼成字符串（移植自 agent/chat.py）"""
    result = await session.call_tool(name, args)
    parts = []
    for block in result.content:
        if hasattr(block, "text"):
            parts.append(block.text)
    return "\n".join(parts) or "(工具无返回)"


def make_mcp_session_factory(url: str):
    """生成 MCP session 工厂：每轮对话新建连接（preview/confirm 的 pending store
    在 MCP 进程内存，跨请求仍配对；对 MCP 重启免疫）"""
    @asynccontextmanager
    async def _factory():
        async with AsyncExitStack() as stack:
            read, write, _ = await stack.enter_async_context(streamablehttp_client(url))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            yield session
    return _factory


class ChatService:
    """按用户维护内存历史与串行锁，SSE 输出 tool_call/answer/error 事件"""

    def __init__(
        self,
        llm_factory: Callable[[], object],
        mcp_session_factory: Callable[[], object],
        history_limit: int | None = None,
    ):
        self._llm_factory = llm_factory
        self._mcp_session_factory = mcp_session_factory
        self._history_limit = history_limit or settings.CHAT_HISTORY_LIMIT
        self._histories: dict[int, list] = {}
        self._locks: dict[int, asyncio.Lock] = {}

    # ---------- 对外接口 ----------

    def reset_history(self, user_id: int) -> None:
        self._histories.pop(user_id, None)

    async def stream_chat(self, user_id: int, message: str) -> AsyncIterator[ChatEvent]:
        """处理一条用户消息，逐个产出 ChatEvent（含最终 answer 或 error）"""
        lock = self._locks.setdefault(user_id, asyncio.Lock())
        async with lock:
            messages = self._get_history(user_id)
            messages.append({"role": "user", "content": message})

            try:
                completed = False
                async for ev in self._run_round(messages):
                    yield ev
                    if ev.event == "answer":
                        completed = True
                # 出错轮次不落历史，避免留下悬空 user/tool 消息污染下一轮
                if completed:
                    self._trim_history(messages)
                    self._histories[user_id] = messages
            except Exception as e:
                yield ChatEvent("error", {"message": f"处理失败：{e}"})

    # ---------- 内部实现 ----------

    def _get_history(self, user_id: int) -> list:
        hist = self._histories.get(user_id)
        if hist is None:
            hist = [{"role": "system", "content": SYSTEM_PROMPT}]
        return list(hist)  # 拷贝，失败时不污染已存历史

    def _trim_history(self, messages: list) -> None:
        limit = self._history_limit
        if len(messages) <= limit:
            return
        system = [m for m in messages if m["role"] == "system"]
        rest = [m for m in messages if m["role"] != "system"]
        # 从最旧开始丢弃，保留 system + 最近 limit-1 条
        rest = rest[-(limit - len(system)):]
        messages[:] = system + rest

    async def _run_round(self, messages: list) -> AsyncIterator[ChatEvent]:
        llm = self._llm_factory()
        async with self._mcp_session_factory() as session:
            tools = await mcp_to_openai_tools(session)

            for _ in range(MAX_TOOL_ITERATIONS):
                try:
                    resp = await asyncio.wait_for(
                        llm.chat.completions.create(model=AI_MODEL, messages=messages, tools=tools),
                        timeout=LLM_TIMEOUT,
                    )
                except asyncio.TimeoutError:
                    yield ChatEvent("error", {"message": "AI 响应超时，请稍后重试"})
                    return
                except Exception as e:
                    yield ChatEvent("error", {"message": f"AI 调用失败：{e}"})
                    return

                msg = resp.choices[0].message

                if not msg.tool_calls:
                    messages.append({"role": "assistant", "content": msg.content})
                    yield ChatEvent("answer", {"content": msg.content})
                    return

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
                    yield ChatEvent("tool_call", {"name": tc.function.name, "arguments": args})
                    try:
                        result = await asyncio.wait_for(
                            call_mcp_tool(session, tc.function.name, args),
                            timeout=LLM_TIMEOUT,
                        )
                    except Exception as e:
                        result = f"工具调用失败：{e}"
                    messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

            yield ChatEvent("error", {"message": "工具调用次数过多，已中止本轮对话"})


def _default_llm_factory() -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.AI_API_KEY, base_url=AI_BASE_URL, timeout=LLM_TIMEOUT)


def make_default_chat_service() -> ChatService:
    return ChatService(_default_llm_factory, make_mcp_session_factory(settings.FOOTBALL_MCP_URL))
