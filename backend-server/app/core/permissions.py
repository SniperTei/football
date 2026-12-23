"""
权限辅助：球队数据写权限校验

模型：
- admin 兜底不受限
- 普通用户只能操作自己球队（my_team_id），且队内角色必须是 owner（队长）
- member 只能查看
"""
from app.models.user import User
from app.service.exceptions import ValidationException


def is_team_owner(user: User) -> bool:
    """用户是否为其球队的负责人"""
    return (user.team_role or "member") == "owner"


def ensure_team_write(user: User, team_id) -> None:
    """校验用户可以写入指定球队的数据，否则抛 ValidationException"""
    if user.is_admin:
        return
    if user.my_team_id != team_id or not is_team_owner(user):
        raise ValidationException("您没有权限操作该球队的数据（仅球队负责人可操作）")
