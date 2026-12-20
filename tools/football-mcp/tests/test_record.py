"""两步制录入工具测试（respx mock 主服务）"""
import time

import respx

from src import pending

BASE = "http://api.test/api"

TEAMS = [
    {"id": 1, "name": "测试我方队"},
    {"id": 2, "name": "EDS"},
]
PLAYERS = [
    {"id": 22, "name": "洗衣服"},
    {"id": 23, "name": "智星"},
]


def _mock_teams_and_players():
    respx.get(f"{BASE}/teams").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": TEAMS}}
    )
    respx.get(f"{BASE}/players/team/1").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": PLAYERS}}
    )



@respx.mock
def test_preview_missing_player_no_pending_id(call_tool):
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 1}, {"name": "不存在的人"}],
    })
    assert "未找到球员：不存在的人" in out
    assert "未生成 pending_id" in out
    assert pending._pending == {}



@respx.mock
def test_preview_ambiguous_player_no_pending_id(call_tool):
    # 只有包含匹配命中多个才算歧义（精确匹配优先）
    players = [{"id": 23, "name": "智星2号"}, {"id": 24, "name": "智星3号"}]
    respx.get(f"{BASE}/teams").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": TEAMS}}
    )
    respx.get(f"{BASE}/players/team/1").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": players}}
    )
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 1, "score_against": 0,
        "players": [{"name": "智星"}],
    })
    assert "匹配到多个" in out
    assert "[23] 智星2号" in out and "[24] 智星3号" in out
    assert pending._pending == {}



@respx.mock
def test_preview_normal_issues_pending_id(call_tool):
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 2}],
    })
    assert "pending_id：" in out
    assert "⚠ 球员进球合计（2）≠ 比分（2）" not in out
    assert len(pending._pending) == 1



@respx.mock
def test_preview_goals_mismatch_warns(call_tool):
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 3, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 1}],
    })
    assert "进球合计（1）≠ 比分（3）" in out



@respx.mock
def test_preview_negative_score_rejected(call_tool):
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": -2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 2}],
    })
    assert "score_for=-2 不合理" in out
    assert "未生成 pending_id" in out
    assert pending._pending == {}


@respx.mock
def test_preview_fractional_goals_rejected(call_tool):
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 1.5}, {"name": "智星", "assists": -3}],
    })
    assert "goals=1.5 不合理" in out
    assert "assists=-3 不合理" in out
    assert "未生成 pending_id" in out
    assert pending._pending == {}


@respx.mock
def test_preview_duplicate_player_rejected(call_tool):
    # 「洗衣」模糊匹配到「洗衣服」，而后者已在名单里 → 同一球员重复出现，应拦截
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 3, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 2}, {"name": "智星", "goals": 1}, {"name": "洗衣"}],
    })
    assert "重复" in out
    assert "洗衣服" in out
    assert "未生成 pending_id" in out
    assert pending._pending == {}


@respx.mock
def test_preview_fuzzy_player_name_warns(call_tool):
    # 输入「洗衣」非精确命中，包含匹配到「洗衣服」→ 预览应提示核对（疑似错别字）
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣", "goals": 2}],
    })
    assert "非精确匹配" in out
    assert "洗衣" in out and "洗衣服" in out


@respx.mock
def test_preview_unknown_opponent_warns_auto_create(call_tool):
    _mock_teams_and_players()
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "新对手队",
        "score_for": 1, "score_against": 0,
        "players": [{"name": "洗衣服", "goals": 1}],
    })
    assert "不存在，确认落库后将自动创建" in out



@respx.mock
def test_preview_ambiguous_opponent_no_pending_id(call_tool):
    # 「EDS」无精确命中，包含匹配命中两个 → 歧义
    teams = [{"id": 1, "name": "测试我方队"}, {"id": 3, "name": "EDS-A队"}, {"id": 4, "name": "EDS-B队"}]
    respx.get(f"{BASE}/teams").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": teams}}
    )
    respx.get(f"{BASE}/players/team/1").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": PLAYERS}}
    )
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 1, "score_against": 0,
    })
    assert "匹配到多个球队" in out
    assert "未生成 pending_id" in out
    assert pending._pending == {}


@respx.mock
def test_preview_my_team_missing(call_tool):
    respx.get(f"{BASE}/teams").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": [{"id": 2, "name": "EDS"}]}}
    )
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 1, "score_against": 0,
    })
    assert "找不到我方球队" in out



@respx.mock
def test_confirm_expired_pending_id(call_tool):
    out = call_tool("confirm_match", {"pending_id": "deadbeef0000"})
    assert "不存在或已过期" in out



@respx.mock
def test_confirm_auto_created_opponent_and_match(call_tool):
    # 后端 POST /matches 按 away_team_name 自动查找/创建对手，MCP 只需传名字
    _mock_teams_and_players()
    call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "新对手队",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 2}],
    })
    pid = next(iter(pending._pending))

    match_route = respx.post(f"{BASE}/matches").respond(
        200,
        json={"code": 200, "msg": "ok", "data": {
            "id": 200, "match_date": "2026-11-30T00:00:00",
            "home_team_name": "测试我方队", "home_score": 2,
            "away_score": 1, "away_team_name": "新对手队",
        }},
    )

    out = call_tool("confirm_match", {"pending_id": pid})
    assert "已录入比赛 #200" in out
    assert "测试我方队 2:1 新对手队" in out

    # 校验落库请求体
    import json
    body = json.loads(match_route.calls.last.request.content)
    assert body["away_team_name"] == "新对手队"
    assert body["home_score"] == 2 and body["away_score"] == 1
    assert body["player_stats"] == [
        {"player_id": 22, "played": True, "goals": 2, "assists": 0}
    ]
    # pending 被消费
    assert pid not in pending._pending



@respx.mock
def test_confirm_api_error_pending_lost(call_tool):
    _mock_teams_and_players()
    call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 2}],
    })
    pid = next(iter(pending._pending))
    respx.post(f"{BASE}/matches").respond(
        200, json={"code": 400, "msg": "比赛日期格式错误", "data": None}
    )
    out = call_tool("confirm_match", {"pending_id": pid})
    assert "落库失败" in out
    assert "比赛日期格式错误" in out
    assert "重新 preview_match" in out
    assert pid not in pending._pending



@respx.mock
def test_pending_ttl_expires():
    pending.put({"x": 1})
    pid = next(iter(pending._pending))
    pending._pending[pid]["ts"] = time.time() - 3600
    assert pending.take(pid) is None



@respx.mock
def test_pending_take_consumes():
    pid = pending.put({"x": 1})
    assert pending.take(pid) == {"x": 1}
    assert pending.take(pid) is None


# ---------- 报名预告预填（notice_id） ----------

NOTICE_10 = {
    "id": 10, "team_id": 1, "match_date": "2026-11-30T00:00:00",
    "opponent_name": "EDS", "status": "open", "match_id": None,
    "signups": [
        {"player_id": 22, "player_name": "洗衣服", "status": "signed_up"},
        {"player_id": 23, "player_name": "智星", "status": "signed_up"},
    ],
}


def _mock_notice(notice=NOTICE_10):
    respx.get(f"{BASE}/notices/10").respond(
        200, json={"code": 200, "msg": "ok", "data": notice}
    )


@respx.mock
def test_preview_notice_prefill_fills_attendance(call_tool):
    _mock_teams_and_players()
    _mock_notice()
    # 显式只带洗衣服（1 球），预告里还有智星 → 智星被预填（0 进球）
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 2}],
        "notice_id": 10,
    })
    assert "报名预填来源：预告 #10" in out
    assert "预填 1 人" in out
    assert "智星 进球0 助攻0（报名预填）" in out
    assert "洗衣服 进球2" in out
    assert "pending_id：" in out
    payload = next(iter(pending._pending.values()))["payload"]
    assert payload["notice_id"] == 10
    ids = {p["player_id"] for p in payload["players"]}
    assert ids == {22, 23}


@respx.mock
def test_preview_notice_prefill_explicit_wins_no_duplicate(call_tool):
    _mock_teams_and_players()
    _mock_notice()
    # 洗衣服/智星 都显式列出且都报名过 → 不重复，显式数据优先
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 1}, {"name": "智星", "goals": 1}],
        "notice_id": 10,
    })
    assert "预填 0 人" in out
    assert "洗衣服 进球1" in out
    payload = next(iter(pending._pending.values()))["payload"]
    assert len(payload["players"]) == 2


@respx.mock
def test_preview_notice_fetch_failure_degrades(call_tool):
    _mock_teams_and_players()
    respx.get(f"{BASE}/notices/10").respond(
        200, json={"code": 404, "msg": "比赛预告 ID 10 不存在", "data": None}
    )
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 1, "score_against": 0,
        "players": [{"name": "洗衣服", "goals": 1}],
        "notice_id": 10,
    })
    assert "⚠ 获取预告 #10 失败" in out
    assert "按显式名单继续" in out
    assert "pending_id：" in out  # 非阻断，仍可落库


@respx.mock
def test_preview_notice_empty_signups_degrades(call_tool):
    _mock_teams_and_players()
    _mock_notice({**NOTICE_10, "signups": []})
    out = call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 1, "score_against": 0,
        "players": [{"name": "洗衣服", "goals": 1}],
        "notice_id": 10,
    })
    assert "没有已报名球员" in out
    assert "pending_id：" in out


@respx.mock
def test_confirm_links_notice_best_effort_success(call_tool):
    _mock_teams_and_players()
    _mock_notice()
    call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 2, "score_against": 1,
        "players": [{"name": "洗衣服", "goals": 2}],
        "notice_id": 10,
    })
    pid = next(iter(pending._pending))
    respx.post(f"{BASE}/matches").respond(
        200, json={"code": 200, "msg": "ok", "data": {
            "id": 200, "match_date": "2026-11-30T00:00:00",
            "home_team_name": "测试我方队", "home_score": 2,
            "away_score": 1, "away_team_name": "EDS",
        }}
    )
    link_route = respx.post(f"{BASE}/notices/10/link").respond(
        200, json={"code": 200, "msg": "ok", "data": {**NOTICE_10, "match_id": 200}}
    )
    out = call_tool("confirm_match", {"pending_id": pid})
    assert "已录入比赛 #200" in out
    assert "已关联报名预告 #10" in out
    assert link_route.call_count == 1


@respx.mock
def test_confirm_link_failure_does_not_lose_match(call_tool):
    _mock_teams_and_players()
    _mock_notice()
    call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 1, "score_against": 0,
        "players": [{"name": "洗衣服", "goals": 1}],
        "notice_id": 10,
    })
    pid = next(iter(pending._pending))
    respx.post(f"{BASE}/matches").respond(
        200, json={"code": 200, "msg": "ok", "data": {
            "id": 201, "match_date": "2026-11-30T00:00:00",
            "home_team_name": "测试我方队", "home_score": 1,
            "away_score": 0, "away_team_name": "EDS",
        }}
    )
    respx.post(f"{BASE}/notices/10/link").respond(
        200, json={"code": 400, "msg": "预告已关联比赛 #99，不能改关联", "data": None}
    )
    out = call_tool("confirm_match", {"pending_id": pid})
    assert "已录入比赛 #201" in out  # 比赛已落库
    assert "⚠ 关联报名预告 #10 失败" in out


@respx.mock
def test_confirm_without_notice_no_link_request(call_tool):
    _mock_teams_and_players()
    call_tool("preview_match", {
        "date": "2026-11-30", "opponent_name": "EDS",
        "score_for": 1, "score_against": 0,
        "players": [{"name": "洗衣服", "goals": 1}],
    })
    pid = next(iter(pending._pending))
    respx.post(f"{BASE}/matches").respond(
        200, json={"code": 200, "msg": "ok", "data": {
            "id": 202, "match_date": "2026-11-30T00:00:00",
            "home_team_name": "测试我方队", "home_score": 1,
            "away_score": 0, "away_team_name": "EDS",
        }}
    )
    link_route = respx.post(f"{BASE}/notices/10/link").respond(
        200, json={"code": 200, "msg": "ok", "data": {}}
    )
    out = call_tool("confirm_match", {"pending_id": pid})
    assert "已录入比赛 #202" in out
    assert link_route.call_count == 0  # 无 notice_id 不发关联请求
