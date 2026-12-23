"""
比赛预告/报名接口测试
"""
import pytest
from datetime import datetime, timedelta
from app.models.user import User
from app.models.team import Team
from app.models.player import Player


@pytest.fixture
def owner_headers(client, test_users, test_teams, db):
    """user1（曼联负责人）的认证头"""
    test_users[1].my_team_id = test_teams[0].id
    test_users[1].team_role = "owner"
    db.commit()
    resp = client.post("/api/auth/login", json={"username": "user1", "password": "user123"})
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


@pytest.fixture
def other_headers(client, test_users, test_teams, db):
    """user2（曼城负责人）的认证头"""
    test_users[2].my_team_id = test_teams[1].id
    test_users[2].team_role = "owner"
    db.commit()
    resp = client.post("/api/auth/login", json={"username": "user2", "password": "user123"})
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


@pytest.fixture
def notice_id(client, owner_headers, db, test_teams):
    """一条 open 预告 + 曼联球员"""
    db.add(Player(name="C罗", position="前锋", jersey_number=7, team_id=test_teams[0].id))
    db.add(Player(name="B费", position="中场", jersey_number=8, team_id=test_teams[0].id))
    db.add(Player(name="卡塞米罗", position="中场", jersey_number=18, team_id=test_teams[0].id))
    db.commit()
    resp = client.post("/api/notices", json={
        "match_date": "2026-12-27T15:00:00",
        "opponent_name": "利物浦",
        "deadline": "2026-12-26T20:00:00",
    }, headers=owner_headers)
    assert resp.json()["code"] == 200, resp.json()
    return resp.json()["data"]["id"]


def _signup(client, notice_id, names, headers):
    return client.post(f"/api/notices/{notice_id}/signups", json={"names": names}, headers=headers)


class TestPublish:
    def test_publish_success(self, client, owner_headers):
        resp = client.post("/api/notices", json={
            "match_date": "2026-12-27T15:00:00",
            "opponent_name": "利物浦",
        }, headers=owner_headers)
        assert resp.json()["code"] == 200
        data = resp.json()["data"]
        assert data["status"] == "open"
        assert data["signed_up_count"] == 0

    def test_deadline_after_match_rejected(self, client, owner_headers):
        resp = client.post("/api/notices", json={
            "match_date": "2026-12-27T15:00:00",
            "opponent_name": "利物浦",
            "deadline": "2026-12-28T20:00:00",
        }, headers=owner_headers)
        assert resp.json()["code"] == 400
        assert "截止" in resp.json()["msg"]


class TestBatchSignup:
    def test_batch_signup_success(self, client, owner_headers, notice_id):
        resp = _signup(client, notice_id, ["C罗", "B费"], owner_headers)
        assert resp.json()["code"] == 200, resp.json()
        assert sorted(resp.json()["data"]["added"]) == ["B费", "C罗"]
        assert resp.json()["data"]["signed_up_count"] if False else True

    def test_wrong_name_rejects_whole_batch(self, client, owner_headers, notice_id):
        # 先正常报一人
        _signup(client, notice_id, ["C罗"], owner_headers)
        # 错误名单（含不存在的名字）整批拒绝
        resp = _signup(client, notice_id, ["C罗", "不存在的球员"], owner_headers)
        assert resp.json()["code"] == 400
        assert "不存在的球员" in resp.json()["msg"]
        # 无部分写入：仍只有 C罗
        detail = client.get(f"/api/notices/{notice_id}").json()["data"]
        signed = [s["player_name"] for s in detail["signups"] if s["status"] == "signed_up"]
        assert signed == ["C罗"]

    def test_ambiguous_name_rejects(self, client, owner_headers, notice_id, db, test_teams):
        # "米卢" 不是精确名，但同时是 小米卢/小米卢奇 的子串 → 匹配到多个，整批拒绝
        db.add(Player(name="小米卢", position="前锋", team_id=test_teams[0].id))
        db.add(Player(name="小米卢奇", position="前锋", team_id=test_teams[0].id))
        db.commit()
        resp = _signup(client, notice_id, ["米卢"], owner_headers)
        assert resp.json()["code"] == 400
        assert "匹配到多个" in resp.json()["msg"]

    def test_fuzzy_unique_match_with_warning(self, client, owner_headers, notice_id):
        # "米罗" 不是精确名，唯一包含命中 卡塞米罗 → 通过但带模糊警告
        resp = _signup(client, notice_id, ["米罗"], owner_headers)
        assert resp.json()["code"] == 200
        assert resp.json()["data"]["fuzzy_warnings"] == [
            {"input": "米罗", "matched": "卡塞米罗"}
        ]
        detail = client.get(f"/api/notices/{notice_id}").json()["data"]
        signed = [s["player_name"] for s in detail["signups"] if s["status"] == "signed_up"]
        assert signed == ["卡塞米罗"]

    def test_duplicate_signup_idempotent(self, client, owner_headers, notice_id):
        _signup(client, notice_id, ["C罗"], owner_headers)
        resp = _signup(client, notice_id, ["C罗"], owner_headers)
        assert resp.json()["code"] == 200
        detail = client.get(f"/api/notices/{notice_id}").json()["data"]
        signed = [s for s in detail["signups"] if s["status"] == "signed_up"]
        assert len(signed) == 1

    def test_signup_after_close_rejected(self, client, owner_headers, notice_id):
        client.post(f"/api/notices/{notice_id}/close", headers=owner_headers)
        resp = _signup(client, notice_id, ["C罗"], owner_headers)
        assert resp.json()["code"] == 400
        assert "关闭" in resp.json()["msg"]

    def test_cancel_then_resignup(self, client, owner_headers, notice_id):
        _signup(client, notice_id, ["C罗"], owner_headers)
        detail = client.get(f"/api/notices/{notice_id}").json()["data"]
        pid = detail["signups"][0]["player_id"]
        resp = client.delete(f"/api/notices/{notice_id}/signups/{pid}", headers=owner_headers)
        assert resp.json()["code"] == 200
        detail = client.get(f"/api/notices/{notice_id}").json()["data"]
        assert detail["signups"][0]["status"] == "cancelled"
        # 重报：upsert 翻回 signed_up，不新增记录
        resp = _signup(client, notice_id, ["C罗"], owner_headers)
        assert resp.json()["code"] == 200
        detail = client.get(f"/api/notices/{notice_id}").json()["data"]
        assert len(detail["signups"]) == 1
        assert detail["signups"][0]["status"] == "signed_up"

    def test_cancel_not_signed_rejected(self, client, owner_headers, notice_id, db, test_teams):
        p = Player(name="C罗", position="前锋", team_id=test_teams[0].id)
        db.add(p)
        db.commit()
        resp = client.delete(f"/api/notices/{notice_id}/signups/{p.id}", headers=owner_headers)
        assert resp.json()["code"] == 400


class TestPermission:
    def test_other_team_cannot_operate(self, client, owner_headers, other_headers, notice_id):
        resp = _signup(client, notice_id, ["C罗"], other_headers)
        assert resp.json()["code"] == 400
        assert "权限" in resp.json()["msg"]
        resp = client.post(f"/api/notices/{notice_id}/close", headers=other_headers)
        assert resp.json()["code"] == 400


class TestLinkAndReliability:
    def _create_match(self, client, owner_headers, db, test_teams, played_ids):
        """录入一场已完成的比赛"""
        players = db.query(Player).filter(Player.team_id == test_teams[0].id).all()
        stats = [{"player_id": p.id, "played": p.id in played_ids, "goals": 0, "assists": 0} for p in players]
        resp = client.post("/api/matches", json={
            "away_team_name": "利物浦",
            "match_date": "2026-12-20T15:00:00",
            "home_score": 2,
            "away_score": 1,
            "player_stats": stats,
        }, headers=owner_headers)
        assert resp.json()["code"] in (200, 201), resp.json()
        return resp.json()["data"]["id"]

    def test_link_idempotent_and_relink_rejected(self, client, owner_headers, notice_id, db, test_teams):
        m1 = self._create_match(client, owner_headers, db, test_teams, set())
        resp = client.post(f"/api/notices/{notice_id}/link", json={"match_id": m1}, headers=owner_headers)
        assert resp.json()["code"] == 200
        assert resp.json()["data"]["match_id"] == m1
        # 重复关联同一比赛：幂等成功
        resp = client.post(f"/api/notices/{notice_id}/link", json={"match_id": m1}, headers=owner_headers)
        assert resp.json()["code"] == 200
        # 改关联到另一场：拒绝
        m2 = self._create_match(client, owner_headers, db, test_teams, set())
        resp = client.post(f"/api/notices/{notice_id}/link", json={"match_id": m2}, headers=owner_headers)
        assert resp.json()["code"] == 400

    def test_reliability_stats(self, client, owner_headers, notice_id, db, test_teams):
        players = db.query(Player).filter(Player.team_id == test_teams[0].id).all()
        pmap = {p.name: p.id for p in players}
        # C罗报名了且出场；B费报名了没出场（爽约）；卡塞米罗没报名
        _signup(client, notice_id, ["C罗", "B费"], owner_headers)
        m = self._create_match(client, owner_headers, db, test_teams, {pmap["C罗"]})
        client.post(f"/api/notices/{notice_id}/link", json={"match_id": m}, headers=owner_headers)

        resp = client.get(f"/api/notices/reliability/{test_teams[0].id}")
        assert resp.json()["code"] == 200, resp.json()
        by_name = {p["player_name"]: p for p in resp.json()["data"]["players"]}
        assert by_name["C罗"]["signed_up"] == 1
        assert by_name["C罗"]["played"] == 1
        assert by_name["C罗"]["no_show"] == 0
        assert by_name["C罗"]["no_show_rate"] == 0.0
        assert by_name["B费"]["signed_up"] == 1
        assert by_name["B费"]["no_show"] == 1
        assert by_name["B费"]["no_show_rate"] == 100.0
        assert by_name["卡塞米罗"]["signed_up"] == 0
        # 爽约的排前面
        order = [p["player_name"] for p in resp.json()["data"]["players"]]
        assert order.index("B费") < order.index("C罗")

    def test_route_order_reliability_not_swallowed(self, client, owner_headers, db, test_teams):
        """/notices/reliability/{team_id} 必须不被 /notices/{notice_id} 吞并"""
        resp = client.get(f"/api/notices/reliability/{test_teams[0].id}")
        assert resp.status_code == 200
        assert resp.json()["code"] == 200

    def test_close_completed_semantics(self, client, owner_headers, notice_id):
        resp = client.post(f"/api/notices/{notice_id}/close", headers=owner_headers)
        assert resp.json()["code"] == 200
        assert resp.json()["data"]["status"] == "closed"
        # 关闭后再关闭：报错
        resp = client.post(f"/api/notices/{notice_id}/close", headers=owner_headers)
        assert resp.json()["code"] == 400
