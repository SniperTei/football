"""
Users API - 用户管理接口层（仅管理员）
"""
from typing import Optional
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.core.database import get_db
from app.api.dependencies import get_current_admin
from app.models.user import User
from app.schemas.user import UserResponse
from app.repository.user import UserRepository
from app.repository.team import TeamRepository
from app.service.exceptions import NotFoundException, ValidationException
from app.utils.response import ResponseHelper

router = APIRouter()

VALID_TEAM_ROLES = ("owner", "member")


class UserAdminUpdate(BaseModel):
    """管理员更新用户（球队绑定 / 队内角色）"""
    my_team_id: Optional[int] = None
    team_role: Optional[str] = None


@router.get("")
async def list_users(
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin)
):
    """获取所有用户（仅管理员）"""
    users = db.query(User).order_by(User.id).all()
    # 经 UserResponse 过滤，避免泄露 hashed_password 等内部字段
    items = [UserResponse.model_validate(u).model_dump() for u in users]
    return ResponseHelper.success_list(
        list_data=items,
        total=len(items),
        msg="获取用户列表成功"
    )


@router.put("/{user_id}")
async def update_user(
    user_id: int,
    data: UserAdminUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin)
):
    """更新用户的球队绑定/队内角色（仅管理员）"""
    user = UserRepository(db).get_by_id(user_id)
    if not user:
        raise NotFoundException("用户", user_id)

    update_data = data.model_dump(exclude_unset=True)
    if not update_data:
        raise ValidationException("没有需要更新的字段")

    if update_data.get("team_role") is not None and update_data["team_role"] not in VALID_TEAM_ROLES:
        raise ValidationException(f"team_role 只能是 {'/'.join(VALID_TEAM_ROLES)}")

    if "my_team_id" in update_data and update_data["my_team_id"] is not None:
        if not TeamRepository(db).get_by_id(update_data["my_team_id"]):
            raise NotFoundException("球队", update_data["my_team_id"])

    if "team_role" in update_data and update_data["team_role"] is not None:
        user.team_role = update_data["team_role"]
    if "my_team_id" in update_data:
        user.my_team_id = update_data["my_team_id"]

    db.commit()
    db.refresh(user)
    return ResponseHelper.success(
        data=UserResponse.model_validate(user).model_dump(),
        msg="更新用户成功"
    )
