"""
为 MCP server 签发长效 JWT（本机单人工具用，默认 10 年）

用法（backend-server 目录，环境与主服务一致）：
    conda run -n ai_learn --no-capture-output python scripts/mint_long_lived_token.py --user admin
    可加 --years 1 自定义有效期
"""
import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.core.config import settings
from app.core.security import create_access_token
from app.models import User

# MCP 场景专用长效时长（绕开 ACCESS_TOKEN_EXPIRE_MINUTES）
DEFAULT_YEARS = 10


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", default="admin", help="用户名（默认 admin）")
    parser.add_argument("--years", type=int, default=DEFAULT_YEARS, help="有效期年数（默认 10）")
    args = parser.parse_args()

    engine = create_engine(settings.DATABASE_URL)
    db = sessionmaker(bind=engine)()
    try:
        user = db.query(User).filter(User.username == args.user).first()
        if not user:
            print(f"用户「{args.user}」不存在")
            return 1
        token = create_access_token(
            data={"sub": str(user.id)},
            expires_delta=timedelta(days=365 * args.years),
        )
        print(token)
        return 0
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
