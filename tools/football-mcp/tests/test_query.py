"""只读查询工具测试（respx mock 主服务）"""
import respx

BASE = "http://api.test/api"


def _teams_envelope(teams):
    return {"code": 200, "msg": "ok", "data": {"list": teams}}


@respx.mock
def test_list_teams_with_keyword(call_tool):
    respx.get(f"{BASE}/teams").respond(
        200, json=_teams_envelope([{"id": 1, "name": "梅州客家队"}, {"id": 2, "name": "EDS"}])
    )
    out = call_tool("list_teams", {"keyword": "梅州"})
    assert out == "[1] 梅州客家队"


@respx.mock
def test_list_teams_empty(call_tool):
    respx.get(f"{BASE}/teams").respond(200, json=_teams_envelope([]))
    out = call_tool("list_teams", {"keyword": "不存在"})
    assert "没有找到" in out


@respx.mock
def test_search_players_requires_args(call_tool):
    out = call_tool("search_players", {})
    assert "team_id 或 keyword" in out


@respx.mock
def test_search_players_by_team(call_tool):
    respx.get(f"{BASE}/players/team/1").respond(
        200,
        json={"code": 200, "msg": "ok", "data": {"list": [
            {"id": 22, "name": "洗衣服", "position": "前锋", "jersey_number": 9, "team_name": "测试我方队"},
        ]}},
    )
    out = call_tool("search_players", {"team_id": 1, "keyword": "洗"})
    assert "[22] 洗衣服 前锋 9号 测试我方队" in out


@respx.mock
def test_recent_matches_formats_scores(call_tool):
    respx.get(f"{BASE}/matches/team/1").respond(
        200,
        json={"code": 200, "msg": "ok", "data": {"list": [
            {"id": 113, "match_date": "2026-03-23T15:00:00", "home_team_name": "测试我方队",
             "home_score": 5, "away_score": 2, "away_team_name": "EDS", "match_type": "friendly"},
            {"id": 114, "match_date": "2026-03-24T15:00:00", "home_team_name": "A",
             "home_score": None, "away_score": None, "away_team_name": "B", "match_type": "friendly"},
        ]}},
    )
    out = call_tool("recent_matches", {"team_id": 1})
    assert "[113] 2026-03-23 测试我方队 5:2 EDS（friendly）" in out
    assert "A ?:? B" in out


@respx.mock
def test_recent_matches_empty(call_tool):
    respx.get(f"{BASE}/matches/team/1").respond(
        200, json={"code": 200, "msg": "ok", "data": {"list": []}}
    )
    out = call_tool("recent_matches", {"team_id": 1})
    assert "暂无比赛记录" in out


@respx.mock
def test_top_scorers(call_tool):
    respx.get(f"{BASE}/stats/goals").respond(
        200,
        json={"code": 200, "msg": "ok", "data": {"list": [
            {"rank": 1, "player_name": "洗衣服", "team_name": "测试我方队",
             "total_goals": 83, "total_assists": 116, "played_matches": 74},
        ]}},
    )
    out = call_tool("top_scorers", {})
    assert "1. 洗衣服（测试我方队） 进球83 助攻116 出场74" in out


@respx.mock
def test_team_stats(call_tool):
    respx.get(f"{BASE}/stats/team/1/stats").respond(
        200,
        json={"code": 200, "msg": "ok", "data": {
            "total_matches": 95, "wins": 52, "draws": 10, "losses": 33,
            "win_rate": 54.74, "goals_for": 524, "goals_against": 457,
            "goal_difference": 67, "clean_sheets": 3,
            "recent_form": [{"result": "W"}, {"result": "L"}],
        }},
    )
    out = call_tool("team_stats", {"team_id": 1})
    assert "总场次95 胜52 平10 负33" in out
    assert "最近：W L" in out


@respx.mock
def test_team_stats_no_matches(call_tool):
    respx.get(f"{BASE}/stats/team/1/stats").respond(
        200,
        json={"code": 200, "msg": "ok", "data": {"total_matches": 0}},
    )
    out = call_tool("team_stats", {"team_id": 1})
    assert "暂无已完成的比赛" in out


@respx.mock
def test_head_to_head_not_found(call_tool):
    respx.get(f"{BASE}/teams").respond(
        200, json=_teams_envelope([{"id": 1, "name": "测试我方队"}])
    )
    out = call_tool("head_to_head", {"team_id": 1, "opponent_name": "不存在的队"})
    assert "没有找到对手" in out


@respx.mock
def test_head_to_head_ambiguous(call_tool):
    # 精确匹配优先；只有包含匹配命中多个才算歧义
    respx.get(f"{BASE}/teams").respond(
        200, json=_teams_envelope([
            {"id": 1, "name": "测试我方队"}, {"id": 4, "name": "STCY-A队"}, {"id": 5, "name": "STCY-B队"},
        ])
    )
    out = call_tool("head_to_head", {"team_id": 1, "opponent_name": "STCY"})
    assert "匹配到多个球队" in out
    assert "[4] STCY-A队" in out and "[5] STCY-B队" in out


@respx.mock
def test_head_to_head_self(call_tool):
    respx.get(f"{BASE}/teams").respond(
        200, json=_teams_envelope([{"id": 1, "name": "测试我方队"}])
    )
    out = call_tool("head_to_head", {"team_id": 1, "opponent_name": "测试我方队"})
    assert "不能是本队自己" in out


@respx.mock
def test_head_to_head_ok(call_tool):
    respx.get(f"{BASE}/teams").respond(
        200, json=_teams_envelope([{"id": 1, "name": "测试我方队"}, {"id": 4, "name": "STCY"}])
    )
    respx.get(f"{BASE}/stats/team/1/head-to-head/4").respond(
        200,
        json={"code": 200, "msg": "ok", "data": {
            "total_matches": 1, "team_wins": 1, "team_draws": 0, "team_losses": 0,
            "team_goals_for": 7, "team_goals_against": 5,
            "recent_matches": [{"date": "2025-05-31T00:00:00", "result": "W", "score": "7-5", "venue": "主场"}],
        }},
    )
    out = call_tool("head_to_head", {"team_id": 1, "opponent_name": "STCY"})
    assert "共交锋1次：我方胜1" in out
    assert "2025-05-31 W 7-5（主场）" in out
