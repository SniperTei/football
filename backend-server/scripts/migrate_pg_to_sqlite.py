"""
一次性迁移脚本：PostgreSQL → SQLite（P4）

- 源端 PG 只读，绝不修改
- 目标 SQLite 先 drop_all 再 create_all，保证干净起点
- 表顺序：teams → users → players → matches → match_players
          → wc_teams → wc_matches → wc_predictions → match_notices → match_signups
          （父表先行，保 id 不变）
- 完成后输出各表行数对照

用法（backend-server 目录下）：
    conda run -n ai_learn --no-capture-output python scripts/migrate_pg_to_sqlite.py
    可选参数 --pg-url（默认读本机开发库）、--sqlite-url（默认写 ./data/football.db）

云服务器数据迁移示例（本机经 SSH 隧道连旧服务器 PG，生产库宿主端口 5443）：
    ssh -L 15443:localhost:5443 root@旧服务器IP   # 保持会话开着
    python scripts/migrate_pg_to_sqlite.py \
        --pg-url "postgresql+psycopg://postgres:密码@localhost:15443/football_platform" \
        --sqlite-url "sqlite:///./data_server/football.db"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models import (
    Team, User, Player, Match, MatchPlayer,
    WCTeam, WCMatch, WCPrediction,
    MatchNotice, MatchSignup,
)

DEFAULT_PG_URL = "postgresql+psycopg://zhengnan@localhost:5432/football_platform_dev"
SQLITE_URL = "sqlite:///./data/football.db"

# (模型, 中文名) 按外键依赖排序
TABLES = [
    (Team, "teams"),
    (User, "users"),
    (Player, "players"),
    (Match, "matches"),
    (MatchPlayer, "match_players"),
    (WCTeam, "wc_teams"),
    (WCMatch, "wc_matches"),
    (WCPrediction, "wc_predictions"),
    (MatchNotice, "match_notices"),
    (MatchSignup, "match_signups"),
]


def get_count(session, model):
    return session.query(model).count()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pg-url", default=DEFAULT_PG_URL)
    parser.add_argument("--sqlite-url", default=SQLITE_URL)
    args = parser.parse_args()

    if args.sqlite_url.startswith("sqlite:///./"):
        Path(args.sqlite_url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
    pg_engine = create_engine(args.pg_url)
    sqlite_engine = create_engine(args.sqlite_url)

    pg_session = sessionmaker(bind=pg_engine)()
    sqlite_session = sessionmaker(bind=sqlite_engine)()

    try:
        # 1. 目标库重建表结构（清掉种子/测试数据）
        Base.metadata.drop_all(sqlite_engine)
        Base.metadata.create_all(sqlite_engine)
        print("SQLite 表结构已重建")

        # 2. 逐表迁移（保 id），每表一个事务
        print(f"{'表':<16}{'PG':>8}{'SQLite':>8}  结果")
        all_ok = True
        for model, name in TABLES:
            rows = pg_session.query(model).all()
            for row in rows:
                sqlite_session.merge(row)  # merge 带主键写入，避免自增冲突
            sqlite_session.commit()
            sqlite_count = get_count(sqlite_session, model)
            ok = sqlite_count == len(rows)
            all_ok = all_ok and ok
            print(f"{name:<16}{len(rows):>8}{sqlite_count:>8}  {'OK' if ok else 'MISMATCH'}")

        # 3. 抽样校验：max(id) 与 PG 一致
        for model, name in TABLES:
            pg_max = pg_session.query(model.id).order_by(model.id.desc()).first()
            sq_max = sqlite_session.query(model.id).order_by(model.id.desc()).first()
            pg_id = pg_max[0] if pg_max else None
            sq_id = sq_max[0] if sq_max else None
            if pg_id != sq_id:
                all_ok = False
                print(f"[WARN] {name} max(id) 不一致: PG={pg_id} SQLite={sq_id}")

        print("\n迁移完成" + ("，全部一致 ✔" if all_ok else "，存在不一致 ✘"))
        return 0 if all_ok else 1
    finally:
        pg_session.close()
        sqlite_session.close()
        pg_engine.dispose()
        sqlite_engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
