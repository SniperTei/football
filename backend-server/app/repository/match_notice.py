from typing import List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.models.match_notice import MatchNotice, MatchSignup
from app.repository.base import BaseRepository


class MatchNoticeRepository(BaseRepository[MatchNotice]):
    """比赛预告 Repository"""

    def __init__(self, db: Session):
        super().__init__(MatchNotice, db)

    def get_by_team(self, team_id: int, skip: int = 0, limit: int = 100) -> List[MatchNotice]:
        """获取球队的所有预告（新→旧）"""
        return self.db.query(MatchNotice).filter(
            MatchNotice.team_id == team_id
        ).order_by(MatchNotice.match_date.desc()).offset(skip).limit(limit).all()

    def get_open(self, team_id: int) -> List[MatchNotice]:
        """获取球队所有 open 状态的预告（按比赛时间升序）"""
        return self.db.query(MatchNotice).filter(
            and_(
                MatchNotice.team_id == team_id,
                MatchNotice.status == "open"
            )
        ).order_by(MatchNotice.match_date.asc()).all()

    def get_by_match_id(self, match_id: int) -> Optional[MatchNotice]:
        """按关联比赛查预告"""
        return self.db.query(MatchNotice).filter(MatchNotice.match_id == match_id).first()

    def link_match(self, notice_id: int, match_id: int) -> Optional[MatchNotice]:
        """回填关联比赛（幂等：已关联同一比赛直接返回）"""
        notice = self.get_by_id(notice_id)
        if not notice:
            return None
        if notice.match_id == match_id:
            return notice
        notice.match_id = match_id
        self.db.commit()
        self.db.refresh(notice)
        return notice


class MatchSignupRepository(BaseRepository[MatchSignup]):
    """报名记录 Repository"""

    def __init__(self, db: Session):
        super().__init__(MatchSignup, db)

    def get_by_notice(self, notice_id: int, status: Optional[str] = None) -> List[MatchSignup]:
        """获取预告的所有报名记录，可按状态过滤"""
        query = self.db.query(MatchSignup).filter(MatchSignup.notice_id == notice_id)
        if status is not None:
            query = query.filter(MatchSignup.status == status)
        return query.order_by(MatchSignup.id.asc()).all()

    def get_by_notice_and_player(self, notice_id: int, player_id: int) -> Optional[MatchSignup]:
        """获取某球员在某预告下的报名记录"""
        return self.db.query(MatchSignup).filter(
            and_(
                MatchSignup.notice_id == notice_id,
                MatchSignup.player_id == player_id
            )
        ).first()

    def upsert_signup(self, notice_id: int, player_id: int, status: str) -> MatchSignup:
        """报名/取消（query-then-insert：有记录则改状态，无则新建，保留历史）"""
        signup = self.get_by_notice_and_player(notice_id, player_id)
        if signup:
            signup.status = status
            self.db.commit()
            self.db.refresh(signup)
            return signup
        return self.create(notice_id=notice_id, player_id=player_id, status=status)

    def get_by_team(self, team_id: int) -> List[MatchSignup]:
        """获取球队所有报名记录（join 预告按球队过滤，供可靠性统计）"""
        return self.db.query(MatchSignup).join(
            MatchNotice, MatchSignup.notice_id == MatchNotice.id
        ).filter(MatchNotice.team_id == team_id).all()
