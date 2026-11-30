"""
权限系统测试
注：TeamMember（OWNER/ADMIN/MEMBER）权限模型已移除，
现模型为：登录用户即可增删改，管理员不受限，未登录返回 403。
"""
import pytest
from fastapi.testclient import TestClient


class TestPermissions:
    """权限系统测试"""

    def test_admin_can_do_anything(self, client: TestClient, admin_token, test_teams):
        """测试管理员可以做任何操作"""
        # 创建球队
        response = client.post(
            "/api/teams",
            json={
                "name": "新球队",
                "description": "管理员创建的球队"
            },
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 201
        team_id = response.json()["data"]["id"]

        # 删除球队
        response = client.delete(
            f"/api/teams/{team_id}",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 204

    def test_owner_can_delete_team(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试球队关联用户可以删除球队"""
        # user1 关联曼联
        team_id = test_teams[0].id
        response = client.delete(
            f"/api/teams/{team_id}",
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 204

    def test_other_user_can_delete_team(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试非关联登录用户也可以删除球队（现模型无归属限制）"""
        # user1 删除曼城（非其关联球队）
        team_id = test_teams[1].id
        response = client.delete(
            f"/api/teams/{team_id}",
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 204

    def test_member_can_delete_team(self, client: TestClient, db, test_teams, test_team_members):
        """测试任意登录用户可以删除球队（现模型无归属限制）"""
        response = client.post("/api/auth/login", json={
            "username": "user2",
            "password": "user123"
        })
        token = response.json()["data"]["access_token"]

        team_id = test_teams[1].id
        response = client.delete(
            f"/api/teams/{team_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 204

    def test_owner_can_create_player(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试登录用户可以创建球员"""
        response = client.post(
            "/api/players",
            json={
                "name": "C罗",
                "position": "前锋",
                "jersey_number": 7,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["code"] == 200

    def test_admin_can_create_player(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试登录用户可以为其他球队创建球员"""
        response = client.post(
            "/api/players",
            json={
                "name": "德布劳内",
                "position": "中场",
                "jersey_number": 17,
                "team_id": test_teams[1].id
            },
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["code"] == 200

    def test_member_can_create_player(self, client: TestClient, db, test_teams, test_team_members):
        """测试任意登录用户可以创建球员"""
        response = client.post("/api/auth/login", json={
            "username": "user2",
            "password": "user123"
        })
        token = response.json()["data"]["access_token"]

        response = client.post(
            "/api/players",
            json={
                "name": "测试球员",
                "position": "前锋",
                "jersey_number": 1,
                "team_id": test_teams[1].id
            },
            headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["code"] == 200
