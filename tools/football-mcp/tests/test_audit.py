"""审计日志测试"""
import respx

from src import audit

BASE = "http://api.test/api"


def test_log_call_writes_line():
    audit.log_call("list_teams", {"keyword": "梅州"}, None, 12)
    content = audit.LOG_FILE.read_text(encoding="utf-8")
    assert "list_teams" in content
    assert '"keyword": "梅州"' in content
    assert "12ms" in content
    assert "| ok" in content


def test_log_call_error_and_truncation():
    audit.log_call("preview_match", {"x": "长" * 300}, ValueError("炸了"), 5)
    content = audit.LOG_FILE.read_text(encoding="utf-8")
    assert "ERR ValueError: 炸了" in content
    assert "…(截断)" in content


@respx.mock
def test_server_audits_tool_calls():
    # 用 server.py 里包了审计层的 mcp 实例（fixture 的裸实例没有包装）
    import asyncio

    from src.server import mcp

    respx.get(f"{BASE}/teams").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": []}}
    )
    audit.LOG_FILE.write_text("", encoding="utf-8")
    asyncio.run(mcp.call_tool("list_teams", {}))
    content = audit.LOG_FILE.read_text(encoding="utf-8")
    assert "list_teams" in content and "| ok" in content
