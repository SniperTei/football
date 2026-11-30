"""api_client 单元测试（respx mock 主服务）"""
import httpx
import respx

from src import api_client
from src.api_client import call, McpApiError

BASE = "http://api.test/api"


@respx.mock
def test_envelope_ok_returns_data():
    respx.get(f"{BASE}/teams").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": [{"id": 1}]}}
    )
    assert call("GET", "/teams") == {"list": [{"id": 1}]}


@respx.mock
def test_envelope_error_raises_with_msg():
    respx.post(f"{BASE}/teams").respond(
        201, json={"code": 400, "msg": "球队名称已存在", "data": None}
    )
    try:
        call("POST", "/teams", json={"name": "x"})
        assert False, "应当抛出 McpApiError"
    except McpApiError as e:
        assert "球队名称已存在" in str(e)
        assert "code=400" in str(e)


@respx.mock
def test_non_envelope_404_raises():
    respx.get(f"{BASE}/players/team/9").respond(404, json={"detail": "Not Found"})
    try:
        call("GET", "/players/team/9")
        assert False, "应当抛出 McpApiError"
    except McpApiError as e:
        assert "404" in str(e)


@respx.mock
def test_non_json_response_raises():
    respx.get(f"{BASE}/teams").respond(200, text="not-json")
    try:
        call("GET", "/teams")
        assert False, "应当抛出 McpApiError"
    except McpApiError as e:
        assert "非 JSON" in str(e)


@respx.mock
def test_connection_error_normalized():
    respx.get(f"{BASE}/teams").mock(side_effect=httpx.ConnectError("boom"))
    try:
        call("GET", "/teams")
        assert False, "应当抛出 McpApiError"
    except McpApiError as e:
        assert "无法连接主服务" in str(e)
        assert "ConnectError" in str(e)


@respx.mock
def test_status_204_returns_none():
    respx.delete(f"{BASE}/matches/1").respond(204)
    assert call("DELETE", "/matches/1") is None


def test_missing_token_raises_before_request():
    try:
        original = api_client.API_TOKEN
        api_client.API_TOKEN = ""
        call("GET", "/teams", auth=True)
        assert False, "应当抛出 McpApiError"
    except McpApiError as e:
        assert "FOOTBALL_API_TOKEN 未配置" in str(e)
    finally:
        api_client.API_TOKEN = original


@respx.mock
def test_auth_sends_bearer_token():
    route = respx.get(f"{BASE}/teams").respond(
        200, json={"code": 200, "msg": "ok", "data": []}
    )
    call("GET", "/teams", auth=True)
    assert route.calls.last.request.headers["Authorization"] == "Bearer unit-test-token"
