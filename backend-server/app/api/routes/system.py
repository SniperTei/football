"""
系统维护路由 - 单机部署形态的备份端点

鉴权：请求头 X-Local-Token 必须等于 settings.BACKUP_TOKEN；
BACKUP_TOKEN 为空（未配置）时端点拒绝调用。
计划任务每日调用，文档见 docs/部署_单机Windows.md
"""
import logging
import secrets

from fastapi import APIRouter, Header, Request

from app.core.config import settings
from app.service import backup_service
from app.utils.response import ResponseHelper

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/backup")
def trigger_backup(request: Request, x_local_token: str = Header(default="")):
    """触发一次 SQLite 备份（X-Local-Token 鉴权，BACKUP_TOKEN 未配置则拒绝）"""
    if not settings.BACKUP_TOKEN:
        return ResponseHelper.error(msg="BACKUP_TOKEN 未配置，备份端点已禁用（在 .env 中设置后重启）", code=503)
    if not secrets.compare_digest(x_local_token, settings.BACKUP_TOKEN):
        return ResponseHelper.error(msg="X-Local-Token 校验失败", code=403)
    try:
        result = backup_service.create_backup()
        return ResponseHelper.success(data=result, msg="备份成功")
    except Exception as e:
        logger.error(f"备份失败: {e}")
        return ResponseHelper.error(msg=f"备份失败: {str(e)}", code=500)
