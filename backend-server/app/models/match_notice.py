from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import TimestampMixin


class MatchNotice(Base, TimestampMixin):
    """比赛预告/报名表（比赛前发布，球员报名后由管理员代录）"""
    __tablename__ = "match_notices"

    id = Column(Integer, primary_key=True, index=True)

    team_id = Column(Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    match_date = Column(DateTime, nullable=False, index=True)  # 预计比赛时间
    opponent_name = Column(String(100), nullable=False)  # 对手名称
    venue = Column(String(200), nullable=True)  # 比赛场地
    deadline = Column(DateTime, nullable=True)  # 报名截止时间
    status = Column(String(20), default="open", nullable=False, index=True)  # open/closed/completed
    match_id = Column(Integer, ForeignKey("matches.id", ondelete="SET NULL"), nullable=True, index=True)  # confirm 后回填
    notes = Column(Text, nullable=True)

    team = relationship("Team")
    match = relationship("Match")
    signups = relationship("MatchSignup", back_populates="notice", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<MatchNotice id={self.id} team_id={self.team_id} opponent={self.opponent_name} status={self.status}>"


class MatchSignup(Base, TimestampMixin):
    """报名记录表（取消=置 cancelled，保留历史供爽约统计）"""
    __tablename__ = "match_signups"

    id = Column(Integer, primary_key=True, index=True)

    notice_id = Column(Integer, ForeignKey("match_notices.id", ondelete="CASCADE"), nullable=False, index=True)
    player_id = Column(Integer, ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), default="signed_up", nullable=False, index=True)  # signed_up/cancelled

    notice = relationship("MatchNotice", back_populates="signups")
    player = relationship("Player")

    # 唯一约束：每个球员对每条预告只有一条记录（重报=改回 signed_up）
    __table_args__ = (
        UniqueConstraint('notice_id', 'player_id', name='uq_notice_signup'),
    )

    def __repr__(self):
        return f"<MatchSignup notice_id={self.notice_id} player_id={self.player_id} status={self.status}>"
