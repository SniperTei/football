"""
测试夹具：在导入 src 前设置环境变量，避免读到本地 .env 的真实配置
"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

# 必须在 import src 之前设置（api_client/record/audit 在模块级读环境变量）
os.environ.setdefault("FOOTBALL_API_BASE", "http://api.test/api")
os.environ.setdefault("FOOTBALL_API_TOKEN", "unit-test-token")
os.environ.setdefault("MY_TEAM_NAME", "测试我方队")
os.environ.setdefault(
    "AUDIT_LOG_DIR", os.path.join(tempfile.gettempdir(), "football_mcp_test_logs")
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402

from src.tools import query, record, signup  # noqa: E402


@pytest.fixture()
def mcp_server() -> FastMCP:
    m = FastMCP("test")
    query.register(m)
    record.register(m)
    signup.register(m)
    return m


@pytest.fixture()
def call_tool(mcp_server):
    """同步调用 MCP 工具，返回拼接后的文本输出"""

    def _call(name: str, args: dict | None = None) -> str:
        result = asyncio.run(mcp_server.call_tool(name, args or {}))
        blocks = result[0] if isinstance(result, tuple) else result
        return "\n".join(b.text for b in blocks if hasattr(b, "text"))

    return _call


@pytest.fixture(autouse=True)
def _clear_pending():
    from src import pending

    pending._pending.clear()
    yield
    pending._pending.clear()
