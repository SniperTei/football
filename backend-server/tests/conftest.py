"""
pytest配置文件
提供测试fixtures和测试客户端
"""
import pytest
import sys
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.insert(0, str(Path(__file__).parent))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.database import Base, get_db
from main import app
from app.core.security import get_password_hash
from app.models import User, Team, Player

# 使用内存数据库进行测试
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,  # 使用静态连接池
    pool_pre_ping=True,
    echo=False
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function", autouse=True)
def db():
    """创建测试数据库（autouse确保在所有需要数据库的测试之前执行）"""
    # 导入所有模型以确保表被创建
    from app.models.user import User as UserModel
    from app.models.team import Team as TeamModel
    from app.models.player import Player as PlayerModel

    # 创建所有表
    Base.metadata.create_all(bind=engine)

    db_session = TestingSessionLocal()
    try:
        yield db_session
    finally:
        db_session.close()
        # 清理所有表
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db):
    """创建测试客户端"""
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def test_users(db):
    """创建测试用户"""
    users = [
        User(
            username="admin",
            email="admin@test.com",
            hashed_password=get_password_hash("admin123"),
            is_admin=True,
            is_active=True
        ),
        User(
            username="user1",
            email="user1@test.com",
            hashed_password=get_password_hash("user123"),
            is_admin=False,
            is_active=True
        ),
        User(
            username="user2",
            email="user2@test.com",
            hashed_password=get_password_hash("user123"),
            is_admin=False,
            is_active=True
        ),
    ]
    for user in users:
        db.add(user)
    db.commit()
    for user in users:
        db.refresh(user)
    return users


@pytest.fixture
def test_teams(db):
    """创建测试球队"""
    teams = [
        Team(name="曼联", description="曼彻斯特联足球俱乐部", founded_year=1878),
        Team(name="曼城", description="曼彻斯特城足球俱乐部", founded_year=1894),
    ]
    for team in teams:
        db.add(team)
    db.commit()
    for team in teams:
        db.refresh(team)
    return teams


@pytest.fixture
def test_team_members(db, test_users, test_teams):
    """为测试用户设置所属球队及队内角色（owner = 球队负责人，可操作球队数据）"""
    # user1 是曼联负责人，user2 是曼城负责人
    test_users[1].my_team_id = test_teams[0].id
    test_users[1].team_role = "owner"
    test_users[2].my_team_id = test_teams[1].id
    test_users[2].team_role = "owner"
    db.commit()
    return [test_users[1], test_users[2]]


@pytest.fixture
def member_token(client, db, test_users, test_teams):
    """普通队员 token（user2 降为曼城的 member，只能查看）"""
    test_users[2].my_team_id = test_teams[0].id
    test_users[2].team_role = "member"
    db.commit()
    response = client.post("/api/auth/login", json={
        "username": "user2",
        "password": "user123"
    })
    return response.json()["data"]["access_token"]


@pytest.fixture
def test_players(db, test_teams):
    """创建测试球员"""
    players = [
        Player(name="C罗", position="前锋", jersey_number=7, team_id=test_teams[0].id),
        Player(name="B费", position="中场", jersey_number=8, team_id=test_teams[0].id),
        Player(name="德布劳内", position="中场", jersey_number=17, team_id=test_teams[1].id),
    ]
    for player in players:
        db.add(player)
    db.commit()
    for player in players:
        db.refresh(player)
    return players


@pytest.fixture
def admin_token(client, test_users):
    """获取管理员token"""
    response = client.post("/api/auth/login", json={
        "username": "admin",
        "password": "admin123"
    })
    return response.json()["data"]["access_token"]


@pytest.fixture
def user_token(client, test_users):
    """获取普通用户token"""
    response = client.post("/api/auth/login", json={
        "username": "user1",
        "password": "user123"
    })
    return response.json()["data"]["access_token"]


@pytest.fixture
def auth_headers(admin_token):
    """获取认证头"""
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def user_auth_headers(user_token):
    """获取普通用户认证头"""
    return {"Authorization": f"Bearer {user_token}"}
