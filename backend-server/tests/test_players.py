"""
球员API测试
"""
import pytest
from fastapi.testclient import TestClient
from app.models.player import Player


class TestPlayers:
    """球员API测试"""

    def test_get_players_empty(self, client: TestClient):
        """测试获取空球员列表"""
        response = client.get("/api/players")
        assert response.status_code == 200
        data = response.json()
        assert data["code"] == 200
        assert len(data["data"]["list"]) == 0

    def test_create_player_unauthorized(self, client: TestClient, test_teams):
        """测试未登录创建球员"""
        response = client.post("/api/players", json={
            "name": "梅西",
            "position": "前锋",
            "jersey_number": 10,
            "team_id": test_teams[0].id
        })
        assert response.status_code == 403  # HTTPBearer 缺失 token 返回 403

    def test_create_player_success(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试成功创建球员"""
        response = client.post(
            "/api/players",
            json={
                "name": "梅西",
                "position": "前锋",
                "jersey_number": 10,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["code"] == 200
        assert data["data"]["name"] == "梅西"

    def test_create_player_no_permission(self, client: TestClient, db, test_teams):
        """测试用户不能为其他球队创建球员（无部分写入）"""
        # 创建一个普通用户，球队是曼城
        from app.core.security import get_password_hash
        from app.models import User
        user = User(
            username="noperm",
            email="noperm@test.com",
            hashed_password=get_password_hash("test123"),
            is_admin=False,
            is_active=True,
            my_team_id=test_teams[1].id
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        # 登录获取token
        response = client.post("/api/auth/login", json={
            "username": "noperm",
            "password": "test123"
        })
        token = response.json()["data"]["access_token"]

        # 为曼联（非自己球队）创建球员 → 拒绝（HTTP 仍 201，业务码 400）
        response = client.post(
            "/api/players",
            json={
                "name": "测试球员",
                "position": "前锋",
                "jersey_number": 1,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {token}"}
        )
        data = response.json()
        assert data["code"] != 200

        # 确认无写入
        assert len(client.get("/api/players").json()["data"]["list"]) == 0

    def test_get_players_by_team(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试获取指定球队的球员"""
        # 先创建几个球员
        client.post(
            "/api/players",
            json={
                "name": "梅西",
                "position": "前锋",
                "jersey_number": 10,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {user_token}"}
        )
        client.post(
            "/api/players",
            json={
                "name": "C罗",
                "position": "前锋",
                "jersey_number": 7,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {user_token}"}
        )

        response = client.get(f"/api/players/team/{test_teams[0].id}")
        assert response.status_code == 200
        data = response.json()
        assert data["code"] == 200
        assert len(data["data"]["list"]) == 2

    def test_update_player_success(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试成功更新球员"""
        # 先创建球员
        create_response = client.post(
            "/api/players",
            json={
                "name": "梅西",
                "position": "前锋",
                "jersey_number": 10,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {user_token}"}
        )
        player_id = create_response.json()["data"]["id"]

        # 更新球员
        response = client.put(
            f"/api/players/{player_id}",
            json={"name": "里奥·梅西"},
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["code"] == 200
        assert data["data"]["name"] == "里奥·梅西"

    def test_delete_player_success(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试成功删除球员"""
        # 先创建球员
        create_response = client.post(
            "/api/players",
            json={
                "name": "测试球员",
                "position": "前锋",
                "jersey_number": 1,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {user_token}"}
        )
        player_id = create_response.json()["data"]["id"]

        # 删除球员
        response = client.delete(
            f"/api/players/{player_id}",
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 204


class TestPlayerTeamIsolation:
    """球队数据隔离测试：每个用户只能操作自己球队的球员"""

    def _login(self, client: TestClient, db, test_teams) -> str:
        """创建并登录一个绑定曼城的用户，返回 token"""
        from app.core.security import get_password_hash
        from app.models import User
        user = User(
            username="user_mc",
            email="user_mc@test.com",
            hashed_password=get_password_hash("test123"),
            is_admin=False,
            is_active=True,
            my_team_id=test_teams[1].id  # 曼城
        )
        db.add(user)
        db.commit()
        response = client.post("/api/auth/login", json={
            "username": "user_mc",
            "password": "test123"
        })
        return response.json()["data"]["access_token"]

    def test_cannot_update_other_team_player(self, client: TestClient, db, test_teams, test_players):
        """测试不能更新其他球队的球员"""
        token = self._login(client, db, test_teams)
        # C罗属于曼联（teams[0]）
        c罗_id = test_players[0].id
        response = client.put(
            f"/api/players/{c罗_id}",
            json={"name": "改名尝试"},
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.json()["code"] != 200

    def test_cannot_delete_other_team_player(self, client: TestClient, db, test_teams, test_players):
        """测试不能删除其他球队的球员"""
        token = self._login(client, db, test_teams)
        c罗_id = test_players[0].id
        response = client.delete(
            f"/api/players/{c罗_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.json()["code"] != 200
        # 确认球员还在
        assert client.get(f"/api/players/{c罗_id}").json()["data"]["name"] == "C罗"

    def test_admin_can_operate_any_team_player(self, client: TestClient, admin_token, test_teams, test_players):
        """测试管理员可操作任意球队的球员"""
        c罗_id = test_players[0].id
        response = client.put(
            f"/api/players/{c罗_id}",
            json={"name": "C罗纳尔多"},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 200
        assert response.json()["code"] == 200
