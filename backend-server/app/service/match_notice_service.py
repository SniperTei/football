"""
MatchNotice Service - 比赛预告/报名业务逻辑层
管理员代报模式：预告发在对话里，球员现实中（微信群）报名，管理员贴名单代录
"""
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session
from datetime import datetime
from app.models.match_notice import MatchNotice, MatchSignup
from app.models.match_player import MatchPlayer
from app.models.user import User
from app.schemas.match_notice import NoticeCreate
from app.repository.match_notice import MatchNoticeRepository, MatchSignupRepository
from app.repository.match import MatchRepository
from app.repository.player import PlayerRepository
from app.repository.team import TeamRepository
from app.service.exceptions import NotFoundException, ValidationException
from app.core.permissions import ensure_team_write


class MatchNoticeService:
    """比赛预告/报名业务逻辑类"""

    def __init__(self, db: Session):
        self.db = db
        self.notice_repo = MatchNoticeRepository(db)
        self.signup_repo = MatchSignupRepository(db)
        self.match_repo = MatchRepository(db)
        self.player_repo = PlayerRepository(db)
        self.team_repo = TeamRepository(db)

    # ---------- 内部工具 ----------

    def _get_notice(self, notice_id: int) -> MatchNotice:
        notice = self.notice_repo.get_by_id(notice_id)
        if not notice:
            raise NotFoundException("比赛预告", notice_id)
        return notice

    def _check_owner(self, notice: MatchNotice, current_user: User):
        """权限：只能操作自己球队的预告（须为球队负责人，admin 兜底）"""
        ensure_team_write(current_user, notice.team_id)

    @staticmethod
    def _aligned(now: datetime, ref: datetime) -> datetime:
        """对齐 tzinfo 后比较（SQLite 存 naive，入参可能带时区）"""
        if now.tzinfo != ref.tzinfo:
            if ref.tzinfo:
                now = now.replace(tzinfo=ref.tzinfo)
            else:
                now = now.replace(tzinfo=None)
        return now

    def _resolve_names(self, team_id: int, names: List[str]) -> Tuple[List[dict], List[str], List[dict], List[dict]]:
        """
        姓名→球员解析（镜像 MCP record.py：精确→包含匹配）。
        返回 (resolved, missing, ambiguous, fuzzy_warnings)。
        missing/ambiguous 由调用方整批拒绝，不做部分写入。
        """
        players = self.player_repo.get_all(team_id=team_id)
        resolved, missing, ambiguous, fuzzy_warnings = [], [], [], []
        for name in names:
            name = str(name).strip()
            if not name:
                continue
            hits = [p for p in players if str(p.name).strip() == name]
            exact = True
            if not hits:
                exact = False
                hits = [p for p in players if name in str(p.name)]
            if len(hits) == 1:
                if not exact:
                    fuzzy_warnings.append({"input": name, "matched": hits[0].name})
                resolved.append({"player_id": hits[0].id, "name": hits[0].name, "exact": exact})
            elif len(hits) > 1:
                ambiguous.append({"name": name, "candidates": [p.name for p in hits]})
            else:
                missing.append(name)
        return resolved, missing, ambiguous, fuzzy_warnings

    @staticmethod
    def _notice_to_dict(notice: MatchNotice, signups: Optional[List[MatchSignup]] = None) -> dict:
        d = {
            "id": notice.id,
            "team_id": notice.team_id,
            "match_date": notice.match_date,
            "opponent_name": notice.opponent_name,
            "venue": notice.venue,
            "deadline": notice.deadline,
            "status": notice.status,
            "match_id": notice.match_id,
            "notes": notice.notes,
            "created_at": notice.created_at,
            "updated_at": notice.updated_at,
        }
        if signups is not None:
            player_ids = {s.player_id for s in signups}
            d["signups"] = [
                {
                    "player_id": s.player_id,
                    "status": s.status,
                    "player_name": s.player.name if s.player else None,
                }
                for s in signups
            ]
            d["signed_up_count"] = sum(1 for s in signups if s.status == "signed_up")
        return d

    # ---------- 预告 ----------

    def create_notice(self, data: NoticeCreate, current_user: User) -> dict:
        team_id = current_user.my_team_id
        if not team_id:
            raise ValidationException("您还没有球队，请先创建球队")
        if not self.team_repo.get_by_id(team_id):
            raise ValidationException("您的球队不存在")
        ensure_team_write(current_user, team_id)

        if data.deadline and data.deadline > data.match_date:
            raise ValidationException("报名截止时间不能晚于比赛时间")

        notice = self.notice_repo.create(
            team_id=team_id,
            match_date=data.match_date,
            opponent_name=data.opponent_name,
            venue=data.venue,
            deadline=data.deadline,
            notes=data.notes,
            status="open",
        )
        return self._notice_to_dict(notice, signups=[])

    def get_notice(self, notice_id: int, with_signups: bool = True) -> dict:
        notice = self._get_notice(notice_id)
        signups = self.signup_repo.get_by_notice(notice_id) if with_signups else None
        return self._notice_to_dict(notice, signups=signups)

    def get_team_notices(self, team_id: int, skip: int = 0, limit: int = 100) -> List[dict]:
        if not self.team_repo.get_by_id(team_id):
            raise NotFoundException("球队", team_id)
        notices = self.notice_repo.get_by_team(team_id, skip, limit)
        return [self._notice_to_dict(n) for n in notices]

    # ---------- 报名 ----------

    def batch_signup_by_names(self, notice_id: int, names: List[str], current_user: User) -> dict:
        """按姓名批量报名（整批拒绝语义：名单里有任何一个问题，全部不写入）"""
        notice = self._get_notice(notice_id)
        self._check_owner(notice, current_user)
        if notice.status != "open":
            raise ValidationException(f"预告 #{notice_id} 已关闭（{notice.status}），不能再报名")

        resolved, missing, ambiguous, fuzzy_warnings = self._resolve_names(notice.team_id, names)
        if missing or ambiguous:
            problems = []
            if missing:
                problems.append(f"未找到球员：{'、'.join(missing)}")
            for a in ambiguous:
                problems.append(f"「{a['name']}」匹配到多个：{'、'.join(a['candidates'])}")
            raise ValidationException("报名名单有误，本次全部未写入，修正后请重新提交。问题：" + "；".join(problems))

        if not resolved:
            raise ValidationException("报名名单为空")

        for r in resolved:
            self.signup_repo.upsert_signup(notice_id, r["player_id"], "signed_up")

        signups = self.signup_repo.get_by_notice(notice_id, status="signed_up")
        return {
            "added": [r["name"] for r in resolved],
            "fuzzy_warnings": fuzzy_warnings,
            "signed_up": [self._signup_with_name(s) for s in signups],
        }

    def add_signup(self, notice_id: int, player_id: int, current_user: User) -> dict:
        """单个补报（按 player_id）"""
        notice = self._get_notice(notice_id)
        self._check_owner(notice, current_user)
        if notice.status != "open":
            raise ValidationException(f"预告 #{notice_id} 已关闭（{notice.status}），不能再报名")
        player = self.player_repo.get_by_id(player_id)
        if not player or player.team_id != notice.team_id:
            raise ValidationException(f"球员 ID {player_id} 不在本队名单中")
        self.signup_repo.upsert_signup(notice_id, player_id, "signed_up")
        return {"added": player.name, "signed_up": [self._signup_with_name(s) for s in self.signup_repo.get_by_notice(notice_id, status="signed_up")]}

    def cancel_signup(self, notice_id: int, player_id: int, current_user: User) -> dict:
        """取消报名（状态翻转，保留历史）"""
        notice = self._get_notice(notice_id)
        self._check_owner(notice, current_user)
        if notice.status == "completed":
            raise ValidationException("预告已完成，不能取消报名")
        signup = self.signup_repo.get_by_notice_and_player(notice_id, player_id)
        if not signup or signup.status != "signed_up":
            raise ValidationException(f"球员 ID {player_id} 未报名这条预告，无需取消")
        self.signup_repo.upsert_signup(notice_id, player_id, "cancelled")
        return {"cancelled": player_id, "signed_up": [self._signup_with_name(s) for s in self.signup_repo.get_by_notice(notice_id, status="signed_up")]}

    @staticmethod
    def _signup_with_name(s: MatchSignup) -> dict:
        return {"player_id": s.player_id, "status": s.status, "player_name": s.player.name if s.player else None}

    # ---------- 关闭 / 关联 ----------

    def close_notice(self, notice_id: int, current_user: User) -> dict:
        notice = self._get_notice(notice_id)
        self._check_owner(notice, current_user)
        if notice.status != "open":
            raise ValidationException(f"预告当前状态为 {notice.status}，只有 open 状态才能关闭")
        notice = self.notice_repo.update(notice_id, status="closed")
        return self._notice_to_dict(notice)

    def link_match(self, notice_id: int, match_id: int, current_user: User) -> dict:
        """预告关联已录入的比赛（confirm 后 best-effort 调用，幂等）"""
        notice = self._get_notice(notice_id)
        self._check_owner(notice, current_user)
        match = self.match_repo.get_by_id(match_id)
        if not match:
            raise NotFoundException("比赛", match_id)
        if notice.match_id and notice.match_id != match_id:
            raise ValidationException(f"预告 #{notice_id} 已关联比赛 #{notice.match_id}，不能改关联到 #{match_id}")
        notice = self.notice_repo.link_match(notice_id, match_id)
        return self._notice_to_dict(notice)

    # ---------- 可靠性统计 ----------

    def get_reliability(self, team_id: int) -> dict:
        """按预告×出勤算每名球员的报名/出场/爽约统计"""
        if not self.team_repo.get_by_id(team_id):
            raise NotFoundException("球队", team_id)
        notices = self.notice_repo.get_by_team(team_id, skip=0, limit=10000)
        players = self.player_repo.get_all(team_id=team_id)
        signups = self.signup_repo.get_by_team(team_id)

        # 批量查 linked 比赛的出勤记录
        linked_ids = [n.match_id for n in notices if n.match_id]
        mp_map = {}
        if linked_ids:
            mps = self.db.query(MatchPlayer).filter(
                MatchPlayer.team_id == team_id,
                MatchPlayer.match_id.in_(linked_ids)
            ).all()
            mp_map = {(mp.match_id, mp.player_id): mp.played for mp in mps}

        # notice→signup 索引
        signup_map = {}
        for s in signups:
            signup_map.setdefault(s.notice_id, {})[s.player_id] = s.status

        stats = {
            p.id: {"player_id": p.id, "player_name": p.name,
                   "notices": 0, "signed_up": 0, "played": 0, "no_show": 0, "linked_signed": 0}
            for p in players
        }
        for n in notices:
            for pid, status in signup_map.get(n.id, {}).items():
                if pid not in stats:
                    continue
                st = stats[pid]
                st["notices"] += 1
                if status == "signed_up":
                    st["signed_up"] += 1
                    if n.match_id:
                        st["linked_signed"] += 1
                        played = mp_map.get((n.match_id, pid))
                        if played:
                            st["played"] += 1
                        elif played is False:
                            st["no_show"] += 1

        result = []
        for st in stats.values():
            st["no_show_rate"] = round(st["no_show"] / st["linked_signed"] * 100, 1) if st["linked_signed"] else 0.0
            st["signup_rate"] = round(st["signed_up"] / st["notices"] * 100, 1) if st["notices"] else 0.0
            result.append(st)
        result.sort(key=lambda x: (-x["no_show_rate"], -x["no_show"]))
        return {"team_id": team_id, "total_notices": len(notices), "players": result}
