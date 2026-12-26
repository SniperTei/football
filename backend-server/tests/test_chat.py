"""
AI 助手对话测试：fake LLM + fake MCP session，不碰网络
"""
import json

import pytest
from types import SimpleNamespace

from app.service.chat_service import ChatService
from app.core.config import settings


# ==================== Fakes ====================

class FakeToolCall:
    def __init__(self, call_id, name, arguments):
        self.id = call_id
        self.function = SimpleNamespace(name=name, arguments=arguments)

    def model_dump(self):
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.function.name, "arguments": self.function.arguments},
        }


class FakeLLM:
    """脚本队列：每次 create 弹出一个响应（tool_call 列表或最终文本）"""

    def __init__(self, script):
        self._script = list(script)

    async def _create(self, **kwargs):
        resp = self._script.pop(0)
        return resp

    @property
    def chat(self):
        return SimpleNamespace(completions=SimpleNamespace(create=self._create))


def llm_text(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
        tool_calls=None, content=content))])


def llm_tool(*tool_calls):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
        tool_calls=list(tool_calls), content=None))])


class FakeMCPSession:
    def __init__(self, tools=None, fail_on=None):
        self.tools = tools or []
        self.fail_on = fail_on or set()
        self.called = []

    async def list_tools(self):
        items = [
            SimpleNamespace(name=n, description=f"工具 {n}", inputSchema=None)
            for n in self.tools
        ]
        return SimpleNamespace(tools=items)

    async def call_tool(self, name, args):
        self.called.append((name, args))
        if name in self.fail_on:
            raise RuntimeError("boom")
        return SimpleNamespace(content=[SimpleNamespace(text=f"结果:{name}:{args.get('q', '')}")])


def fake_mcp_factory(session=None):
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _factory():
        yield session or FakeMCPSession()
    return _factory


async def collect(service, user_id, message):
    return [ev async for ev in service.stream_chat(user_id, message)]


# ==================== 服务层 ====================

@pytest.mark.asyncio
async def test_pure_answer():
    svc = ChatService(lambda: FakeLLM([llm_text("你好")]), fake_mcp_factory())
    events = await collect(svc, 1, "你好")
    assert [(e.event, e.data) for e in events] == [("answer", {"content": "你好"})]


@pytest.mark.asyncio
async def test_tool_call_then_answer():
    session = FakeMCPSession(tools=["get_stats"])
    tc = FakeToolCall("call1", "get_stats", json.dumps({"q": "上周"}, ensure_ascii=False))
    svc = ChatService(
        lambda: FakeLLM([llm_tool(tc), llm_text("上周数据如下")]),
        fake_mcp_factory(session),
    )
    events = await collect(svc, 1, "上周数据")
    assert [e.event for e in events] == ["tool_call", "answer"]
    assert events[0].data == {"name": "get_stats", "arguments": {"q": "上周"}}
    assert events[1].data == {"content": "上周数据如下"}
    assert session.called == [("get_stats", {"q": "上周"})]


@pytest.mark.asyncio
async def test_tool_error_does_not_break_stream():
    session = FakeMCPSession(tools=["broken"], fail_on={"broken"})
    tc = FakeToolCall("call1", "broken", "{}")
    svc = ChatService(
        lambda: FakeLLM([llm_tool(tc), llm_text("工具坏了")]),
        fake_mcp_factory(session),
    )
    events = await collect(svc, 1, "test")
    assert [e.event for e in events] == ["tool_call", "answer"]
    assert events[-1].data == {"content": "工具坏了"}


@pytest.mark.asyncio
async def test_invalid_tool_args_downgraded():
    session = FakeMCPSession(tools=["t"])
    tc = FakeToolCall("c1", "t", "{not json")
    svc = ChatService(
        lambda: FakeLLM([llm_tool(tc), llm_text("ok")]),
        fake_mcp_factory(session),
    )
    events = await collect(svc, 1, "test")
    assert events[0].data["arguments"] == {}
    assert session.called == [("t", {})]


@pytest.mark.asyncio
async def test_history_trim_keeps_system():
    svc = ChatService(lambda: FakeLLM([llm_text("a")]), fake_mcp_factory(), history_limit=5)
    for i in range(10):
        await collect(svc, 7, f"消息{i}")
    hist = svc._histories[7]
    assert len(hist) == 5
    assert hist[0]["role"] == "system"
    # 保留最近的两轮完整对话
    assert hist[-2]["content"] == "消息9"
    assert hist[-1] == {"role": "assistant", "content": "a"}


@pytest.mark.asyncio
async def test_reset_history():
    svc = ChatService(lambda: FakeLLM([llm_text("a")]), fake_mcp_factory())
    await collect(svc, 8, "hi")
    assert 8 in svc._histories
    svc.reset_history(8)
    assert 8 not in svc._histories


@pytest.mark.asyncio
async def test_llm_error_yields_error_event():
    class BoomLLM:
        @property
        def chat(self):
            raise RuntimeError("llm down")

    svc = ChatService(lambda: BoomLLM(), fake_mcp_factory())
    events = await collect(svc, 9, "hi")
    assert len(events) == 1
    assert events[0].event == "error"
    assert "llm down" in events[0].data["message"]
    # 失败不污染历史
    assert 9 not in svc._histories


# ==================== HTTP 集成 ====================

def parse_sse(body: str):
    events = []
    for block in body.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        event_type, data = None, None
        for line in block.split("\n"):
            if line.startswith("event: "):
                event_type = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        events.append((event_type, data))
    return events


@pytest.fixture
def chat_client(client, monkeypatch):
    """替换 chat_service 为 fake，并保证 AI_API_KEY 非空"""
    from app.api.routes import chat as chat_route

    session = FakeMCPSession(tools=["get_stats"])
    tc = FakeToolCall("c1", "get_stats", json.dumps({"q": "测试"}, ensure_ascii=False))
    svc = ChatService(
        lambda: FakeLLM([llm_tool(tc), llm_text("fake 回答")]),
        fake_mcp_factory(session),
    )
    monkeypatch.setattr(chat_route, "chat_service", svc)
    monkeypatch.setattr(settings, "AI_API_KEY", "test-key")
    return client


def test_http_chat_stream(chat_client, admin_token):
    resp = chat_client.post(
        "/api/chat", json={"message": "查一下"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(resp.text)
    assert [e[0] for e in events] == ["tool_call", "answer"]
    assert events[1][1] == {"content": "fake 回答"}


def test_http_chat_reset(chat_client, admin_token):
    resp = chat_client.post(
        "/api/chat/reset", headers={"Authorization": f"Bearer {admin_token}"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 200
    assert body["msg"] == "会话已清空"


def test_http_chat_unauthorized(client):
    # HTTPBearer(auto_error=True) 对缺失 Authorization 返回 403
    resp = client.post("/api/chat", json={"message": "你好"})
    assert resp.status_code == 403


def test_http_chat_empty_message(client, admin_token):
    resp = client.post(
        "/api/chat", json={"message": ""},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 422


def test_http_chat_no_api_key(client, admin_token, monkeypatch):
    from app.api.routes import chat as chat_route

    monkeypatch.setattr(settings, "AI_API_KEY", "")
    resp = client.post(
        "/api/chat", json={"message": "你好"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 400
    assert "AI_API_KEY" in body["msg"]
