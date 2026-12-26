import json

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.chat import ChatRequest
from app.utils.response import ResponseHelper
from app.service.chat_service import make_default_chat_service

router = APIRouter()

# 模块级单例（历史存内存，重启丢失；测试里可整体替换）
chat_service = make_default_chat_service()


def _sse(event_type: str, data: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("")
async def chat(
    req: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    """AI 助手对话（SSE 流式返回 tool_call / answer / error 事件）"""
    if not settings.AI_API_KEY:
        return ResponseHelper.error(msg="未配置 AI_API_KEY，无法使用 AI 助手", code=400)

    user_id = current_user.id

    async def gen():
        async for ev in chat_service.stream_chat(user_id, req.message):
            yield _sse(ev.event, ev.data)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/reset")
async def reset_chat(current_user: User = Depends(get_current_user)):
    """清空当前用户对话历史"""
    chat_service.reset_history(current_user.id)
    return ResponseHelper.success(msg="会话已清空")
