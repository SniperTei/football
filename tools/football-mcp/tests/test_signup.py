"""报名类工具测试（respx mock 主服务）"""
import respx

from src.api_client import call

BASE = "http://api.test/api"

TEAMS = [{"id": 1, "name": "测试我方队"}]
PLAYERS = [
    {"id": 22, "name": "洗衣服"},
    {"id": 23, "name": "智星"},
]

NOTICE_1 = {
    "id": 10, "team_id": 1, "match_date": "2026-12-27T00:00:00",
    "opponent_name": "利物浦", "venue": None, "deadline": "2026-12-26T23:59:59",
    "status": "open", "match_id": None, "notes": None,
    "signups": [],
}


def _mock_base():
    respx.get(f"{BASE}/teams").respond(200, json={"code": 200, "msg": "ok", "data": {"list": TEAMS}})
    respx.get(f"{BASE}/players/team/1").respond(200, json={"code": 200, "msg": "ok", "data": {"list": PLAYERS}})


def _mock_open_notices(open_notices: list):
    respx.get(f"{BASE}/notices/team/1").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": open_notices, "total": len(open_notices)}}
    )


def _mock_notice_detail(notice: dict):
    respx.get(f"{BASE}/notices/{notice['id']}").respond(
        200, json={"code": 200, "msg": "ok", "data": notice}
    )


def _notice(**over):
    n = {**NOTICE_1, **over}
    return n


class TestPublish:
    @respx.mock
    def test_publish_success(self, call_tool):
        route = respx.post(f"{BASE}/notices").respond(
            200, json={"code": 200, "msg": "ok", "data": _notice()}
        )
        out = call_tool("publish_match_notice", {
            "date": "2026-12-27", "opponent_name": "利物浦", "deadline": "2026-12-26",
        })
        assert "已发布报名预告 #10" in out
        assert "利物浦" in out
        body = route.calls.last.request.read()
        import json
        sent = json.loads(body)
        assert sent["match_date"] == "2026-12-27T00:00:00"
        assert sent["deadline"] == "2026-12-26T23:59:59"

    @respx.mock
    def test_publish_error_passthrough(self, call_tool):
        respx.post(f"{BASE}/notices").respond(
            200, json={"code": 400, "msg": "报名截止时间不能晚于比赛时间", "data": None}
        )
        out = call_tool("publish_match_notice", {
            "date": "2026-12-27", "opponent_name": "利物浦", "deadline": "2026-12-28",
        })
        assert "错误" in out
        assert "截止" in out


class TestPickNotice:
    @respx.mock
    def test_signup_no_open_notice_prompts_publish(self, call_tool):
        _mock_base()
        _mock_open_notices([])
        out = call_tool("signup_players", {"names": ["洗衣服"]})
        assert "没有进行中的报名预告" in out
        assert "publish_match_notice" in out

    @respx.mock
    def test_signup_multiple_open_lists_them(self, call_tool):
        _mock_base()
        n1 = _notice(id=10, opponent_name="利物浦")
        n2 = _notice(id=11, opponent_name="曼城", match_date="2027-01-03T00:00:00")
        _mock_open_notices([n1, n2])
        out = call_tool("signup_players", {"names": ["洗衣服"]})
        assert "多条进行中的报名预告" in out
        assert "#10" in out and "#11" in out

    @respx.mock
    def test_signup_single_open_auto_picked(self, call_tool):
        _mock_base()
        n = _notice(signups=[])
        _mock_open_notices([n])
        respx.post(f"{BASE}/notices/10/signups").respond(
            200, json={"code": 200, "msg": "ok", "data": {
                "added": ["洗衣服"], "fuzzy_warnings": [],
                "signed_up": [{"player_id": 22, "player_name": "洗衣服", "status": "signed_up"}],
            }}
        )
        out = call_tool("signup_players", {"names": ["洗衣服"]})
        assert "报名成功：洗衣服" in out
        assert "当前已报名（1 人）：洗衣服" in out


class TestSignupBlocking:
    @respx.mock
    def test_bad_names_error_passthrough(self, call_tool):
        _mock_base()
        _mock_open_notices([_notice()])
        respx.post(f"{BASE}/notices/10/signups").respond(
            200, json={"code": 400, "msg": "报名名单有误，本次全部未写入。问题：未找到球员：不存在的人", "data": None}
        )
        out = call_tool("signup_players", {"names": ["洗衣服", "不存在的人"]})
        assert "错误" in out
        assert "本次全部未写入" in out
        assert "不存在的人" in out

    @respx.mock
    def test_fuzzy_warning_shown(self, call_tool):
        _mock_base()
        _mock_open_notices([_notice()])
        respx.post(f"{BASE}/notices/10/signups").respond(
            200, json={"code": 200, "msg": "ok", "data": {
                "added": ["智星"], "fuzzy_warnings": [{"input": "智星2", "matched": "智星"}],
                "signed_up": [{"player_id": 23, "player_name": "智星", "status": "signed_up"}],
            }}
        )
        out = call_tool("signup_players", {"names": ["智星2"]})
        assert "非精确匹配" in out
        assert "智星2" in out and "智星" in out
        assert "请向用户核对" in out


class TestCancel:
    @respx.mock
    def test_cancel_missing_name_no_request(self, call_tool):
        _mock_base()
        _mock_open_notices([_notice()])
        delete_route = respx.delete(f"{BASE}/notices/10/signups/22").respond(
            200, json={"code": 200, "msg": "ok", "data": {"cancelled": 22, "signed_up": []}}
        )
        out = call_tool("cancel_signup", {"name": "不存在的人"})
        assert "未找到球员" in out
        assert delete_route.call_count == 0

    @respx.mock
    def test_cancel_success(self, call_tool):
        _mock_base()
        _mock_open_notices([_notice()])
        delete_route = respx.delete(f"{BASE}/notices/10/signups/22").respond(
            200, json={"code": 200, "msg": "ok", "data": {
                "cancelled": 22,
                "signed_up": [{"player_id": 23, "player_name": "智星", "status": "signed_up"}],
            }}
        )
        out = call_tool("cancel_signup", {"name": "洗衣服"})
        assert "已取消 洗衣服" in out
        assert "智星" in out
        assert delete_route.call_count == 1


class TestListAndClose:
    @respx.mock
    def test_list_signups(self, call_tool):
        _mock_base()
        _mock_open_notices([_notice(signups=[
            {"player_id": 22, "player_name": "洗衣服", "status": "signed_up"},
            {"player_id": 23, "player_name": "智星", "status": "cancelled"},
        ])])
        out = call_tool("list_signups", {})
        assert "#10" in out
        assert "已报名（1 人）：洗衣服" in out
        assert "已取消（1 人）：智星" in out

    @respx.mock
    def test_close_notice(self, call_tool):
        respx.post(f"{BASE}/notices/10/close").respond(
            200, json={"code": 200, "msg": "ok", "data": _notice(status="closed")}
        )
        out = call_tool("close_notice", {"notice_id": 10})
        assert "已关闭" in out

    @respx.mock
    def test_close_error_passthrough(self, call_tool):
        respx.post(f"{BASE}/notices/10/close").respond(
            200, json={"code": 400, "msg": "预告当前状态为 closed，只有 open 状态才能关闭", "data": None}
        )
        out = call_tool("close_notice", {"notice_id": 10})
        assert "错误" in out
        assert "只有 open 状态" in out


class TestStats:
    @respx.mock
    def test_stats_table(self, call_tool):
        _mock_base()
        respx.get(f"{BASE}/notices/reliability/1").respond(
            200, json={"code": 200, "msg": "ok", "data": {
                "team_id": 1, "total_notices": 2,
                "players": [
                    {"player_id": 22, "player_name": "洗衣服", "notices": 2, "signed_up": 2,
                     "played": 1, "no_show": 1, "linked_signed": 2, "no_show_rate": 50.0, "signup_rate": 100.0},
                    {"player_id": 23, "player_name": "智星", "notices": 2, "signed_up": 1,
                     "played": 1, "no_show": 0, "linked_signed": 1, "no_show_rate": 0.0, "signup_rate": 50.0},
                ],
            }}
        )
        out = call_tool("signup_stats", {})
        assert "报名可靠性统计" in out
        assert "洗衣服" in out and "50.0%" in out
        # 爽约率降序：洗衣服在前
        assert out.index("洗衣服") < out.index("智星")

    @respx.mock
    def test_stats_empty(self, call_tool):
        _mock_base()
        respx.get(f"{BASE}/notices/reliability/1").respond(
            200, json={"code": 200, "msg": "ok", "data": {"team_id": 1, "total_notices": 0, "players": []}}
        )
        out = call_tool("signup_stats", {})
        assert "还没有报名数据" in out
