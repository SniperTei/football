"""
MatchNotices API - 比赛预告/报名接口层
注意：/reliability/{team_id} 必须注册在 /{notice_id} 之前，否则路径被吞并
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.user import User
from app.schemas.match_notice import NoticeCreate, BatchSignupRequest, LinkMatchRequest
from app.api.dependencies import get_current_user, get_optional_user
from app.service.match_notice_service import MatchNoticeService
from app.service.exceptions import BusinessException
from app.utils.response import ResponseHelper

router = APIRouter()


@router.post("", status_code=201)
async def create_notice(
    data: NoticeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """发布比赛预告（需要登录，挂在自己球队下）"""
    try:
        service = MatchNoticeService(db)
        notice = service.create_notice(data, current_user)
        return ResponseHelper.success(data=notice, msg="发布比赛预告成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=400)


@router.get("/team/{team_id}")
async def get_team_notices(
    team_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_optional_user)
):
    """获取球队的预告列表（不需要登录）"""
    try:
        service = MatchNoticeService(db)
        notices = service.get_team_notices(team_id, skip, limit)
        return ResponseHelper.success_list(list_data=notices, total=len(notices), msg="获取预告列表成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=404)


@router.get("/reliability/{team_id}")
async def get_reliability(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_optional_user)
):
    """获取球队报名可靠性统计（爽约率/报名率，不需要登录）"""
    try:
        service = MatchNoticeService(db)
        data = service.get_reliability(team_id)
        return ResponseHelper.success(data=data, msg="获取报名可靠性统计成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=404)


@router.get("/{notice_id}")
async def get_notice(
    notice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_optional_user)
):
    """获取预告详情（含报名名单，不需要登录）"""
    try:
        service = MatchNoticeService(db)
        notice = service.get_notice(notice_id)
        return ResponseHelper.success(data=notice, msg="获取预告详情成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=404)


@router.post("/{notice_id}/signups")
async def batch_signup(
    notice_id: int,
    data: BatchSignupRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """按姓名批量报名（整批拒绝：名单有误时全部不写入）"""
    try:
        service = MatchNoticeService(db)
        result = service.batch_signup_by_names(notice_id, data.names, current_user)
        return ResponseHelper.success(data=result, msg="批量报名成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=400)


@router.post("/{notice_id}/signups/{player_id}")
async def add_signup(
    notice_id: int,
    player_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """单个补报（按 player_id）"""
    try:
        service = MatchNoticeService(db)
        result = service.add_signup(notice_id, player_id, current_user)
        return ResponseHelper.success(data=result, msg="补报成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=400)


@router.delete("/{notice_id}/signups/{player_id}")
async def cancel_signup(
    notice_id: int,
    player_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """取消报名（状态置 cancelled，保留历史）"""
    try:
        service = MatchNoticeService(db)
        result = service.cancel_signup(notice_id, player_id, current_user)
        return ResponseHelper.success(data=result, msg="取消报名成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=400)


@router.post("/{notice_id}/close")
async def close_notice(
    notice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """关闭预告（停止报名）"""
    try:
        service = MatchNoticeService(db)
        notice = service.close_notice(notice_id, current_user)
        return ResponseHelper.success(data=notice, msg="关闭预告成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=400)


@router.post("/{notice_id}/link")
async def link_match(
    notice_id: int,
    data: LinkMatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """预告关联已录入的比赛（幂等）"""
    try:
        service = MatchNoticeService(db)
        notice = service.link_match(notice_id, data.match_id, current_user)
        return ResponseHelper.success(data=notice, msg="关联比赛成功")
    except BusinessException as e:
        return ResponseHelper.error(msg=str(e), code=400)
