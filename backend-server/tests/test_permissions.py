"""
权限系统测试
注：TeamMember（OWNER/ADMIN/MEMBER）权限模型已移除。
现模型：每个用户只能操作自己球队（user.my_team_id），admin 兜底不受限，未登录返回 403。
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

    def test_other_user_cannot_delete_team(self, client: TestClient, user_token, test_teams, test_team_members):
        """测试用户不能删除其他人的球队"""
        # user1（曼联）删除曼城
        team_id = test_teams[1].id
        response = client.delete(
            f"/api/teams/{team_id}",
            headers={"Authorization": f"Bearer {user_token}"}
        )
        data = response.json()
        assert data["code"] != 200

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

    def test_admin_can_create_player_for_any_team(self, client: TestClient, admin_token, test_teams, test_team_members):
        """测试管理员可以为任意球队创建球员"""
        response = client.post(
            "/api/players",
            json={
                "name": "德布劳内",
                "position": "中场",
                "jersey_number": 17,
                "team_id": test_teams[1].id
            },
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.status_code == 201
        data = response.json()
        assert data["code"] == 200

    def test_member_can_create_player(self, client: TestClient, db, test_teams, test_team_members):
        """测试球队负责人可以为自己球队创建球员"""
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


class TestTeamRole:
    """队内角色测试：owner 可写，member 只能查看，admin 可调整角色"""

    def test_member_cannot_create_player(self, client: TestClient, member_token, test_teams):
        """测试 member 不能创建球员"""
        response = client.post(
            "/api/players",
            json={
                "name": "测试球员",
                "position": "前锋",
                "jersey_number": 1,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {member_token}"}
        )
        data = response.json()
        assert data["code"] != 200

    def test_member_cannot_create_match(self, client: TestClient, member_token, test_teams):
        """测试 member 不能录入比赛"""
        from datetime import datetime, timedelta
        match_date = (datetime.now() - timedelta(days=1)).isoformat()
        response = client.post(
            "/api/matches",
            json={
                "match_date": match_date,
                "away_team_name": "对手队",
                "home_score": 1,
                "away_score": 0
            },
            headers={"Authorization": f"Bearer {member_token}"}
        )
        data = response.json()
        assert data["code"] != 200

    def test_admin_can_promote_member_to_owner(self, client: TestClient, admin_token, member_token,
                                               test_users, test_teams, db):
        """测试管理员可将 member 升为 owner，升后可写"""
        user2 = test_users[2]
        response = client.put(
            f"/api/users/{user2.id}",
            json={"team_role": "owner"},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.json()["code"] == 200
        assert response.json()["data"]["team_role"] == "owner"

        db.expire_all()  # 让请求侧的 session 重新读取

        # 升级后可创建球员
        response = client.post(
            "/api/players",
            json={
                "name": "新球员",
                "position": "前锋",
                "jersey_number": 9,
                "team_id": test_teams[0].id
            },
            headers={"Authorization": f"Bearer {member_token}"}
        )
        assert response.json()["code"] == 200

    def test_admin_can_rebind_user_team(self, client: TestClient, admin_token, test_users, test_teams):
        """测试管理员可调整用户的球队绑定"""
        user1 = test_users[1]
        response = client.put(
            f"/api/users/{user1.id}",
            json={"my_team_id": test_teams[1].id, "team_role": "member"},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.json()["code"] == 200
        assert response.json()["data"]["my_team_id"] == test_teams[1].id
        assert response.json()["data"]["team_role"] == "member"

    def test_admin_can_list_users(self, client: TestClient, admin_token, test_users):
        """测试管理员可查看用户列表"""
        response = client.get(
            "/api/users",
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.json()["code"] == 200
        assert response.json()["data"]["total"] >= 3

    def test_non_admin_cannot_list_users(self, client: TestClient, user_token):
        """测试普通用户不能访问用户管理"""
        response = client.get(
            "/api/users",
            headers={"Authorization": f"Bearer {user_token}"}
        )
        assert response.status_code == 403

    def test_invalid_role_rejected(self, client: TestClient, admin_token, test_users):
        """测试非法角色被拒绝"""
        response = client.put(
            f"/api/users/{test_users[1].id}",
            json={"team_role": "superuser"},
            headers={"Authorization": f"Bearer {admin_token}"}
        )
        assert response.json()["code"] != 200
