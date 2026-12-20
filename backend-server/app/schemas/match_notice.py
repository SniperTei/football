from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class NoticeCreate(BaseModel):
    """发比赛预告"""
    match_date: datetime = Field(..., description="预计比赛时间")
    opponent_name: str = Field(..., min_length=1, max_length=100, description="对手名称")
    venue: Optional[str] = Field(None, max_length=200, description="比赛场地")
    deadline: Optional[datetime] = Field(None, description="报名截止时间（须早于比赛时间）")
    notes: Optional[str] = Field(None, description="备注")


class BatchSignupRequest(BaseModel):
    """按姓名批量报名"""
    names: List[str] = Field(..., min_length=1, description="球员姓名列表（一个错名整批拒绝）")


class LinkMatchRequest(BaseModel):
    """预告关联已录入的比赛"""
    match_id: int = Field(..., description="比赛ID")


class MatchSignupResponse(BaseModel):
    """报名记录"""
    id: int
    player_id: int
    player_name: Optional[str] = None
    status: str

    model_config = {"from_attributes": True}


class MatchNoticeResponse(BaseModel):
    """预告响应"""
    id: int
    team_id: int
    match_date: datetime
    opponent_name: str
    venue: Optional[str] = None
    deadline: Optional[datetime] = None
    status: str
    match_id: Optional[int] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
