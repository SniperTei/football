"""
football_platform REST API 客户端封装

职责：
- 统一请求（Bearer 鉴权、超时、重试一次）
- 解析业务信封：HTTP 成功后看 body.code，非 200 抛 McpApiError（msg 中文化透传）
"""
import os
from typing import Any, Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

API_BASE = os.getenv("FOOTBALL_API_BASE", "http://127.0.0.1:8021/api").rstrip("/")
API_TOKEN = os.getenv("FOOTBALL_API_TOKEN", "")


class McpApiError(Exception):
    """主服务返回的业务错误（信封 code != 200 或网络/HTTP 错误）"""


def _headers(auth: bool) -> dict:
    h = {"Content-Type": "application/json"}
    if auth:
        if not API_TOKEN:
            raise McpApiError("FOOTBALL_API_TOKEN 未配置（在 .env 中设置后重启）")
        h["Authorization"] = f"Bearer {API_TOKEN}"
    return h


def call(
    method: str,
    path: str,
    *,
    json: Optional[dict] = None,
    params: Optional[dict] = None,
    auth: bool = False,
) -> Any:
    """
    调用主服务 API，返回信封中的 data 字段。
    业务失败抛 McpApiError(msg)，网络/HTTP 错误同样归一到 McpApiError。
    """
    url = f"{API_BASE}{path}"
    try:
        # trust_env=False：本地 API 不走系统代理，也避免代理干扰测试 mock
        with httpx.Client(timeout=15, trust_env=False) as client:
            resp = client.request(
                method, url, json=json, params=params, headers=_headers(auth)
            )
    except httpx.HTTPError as e:
        raise McpApiError(
            f"无法连接主服务（{API_BASE}），请确认 FootballPlatform 后端已启动：{e.__class__.__name__}"
        )

    if resp.status_code == 204:
        return None
    try:
        body = resp.json()
    except ValueError:
        resp.raise_for_status()
        raise McpApiError(f"主服务返回非 JSON 响应（HTTP {resp.status_code}）")

    # 信封：{code, msg, data}；非信封（如 404 detail）也归一
    if isinstance(body, dict) and "code" in body:
        if body["code"] == 200:
            return body.get("data")
        raise McpApiError(f"{body.get('msg', '未知业务错误')}（code={body['code']}）")

    if resp.status_code >= 400:
        detail = body.get("detail") if isinstance(body, dict) else body
        raise McpApiError(f"HTTP {resp.status_code}: {detail}")
    return body
