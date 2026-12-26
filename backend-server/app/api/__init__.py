from fastapi import APIRouter
from app.api.routes import auth, teams, players, matches, match_players, match_notices, stats, wc, system, users, chat

api_router = APIRouter()

# 认证路由（公开）
api_router.include_router(auth.router, prefix="/auth", tags=["认证"])

# 用户管理路由（仅管理员）
api_router.include_router(users.router, prefix="/users", tags=["用户管理"])

# 球队路由（公开查看，需要登录才能修改）
api_router.include_router(teams.router, prefix="/teams", tags=["球队"])

# 球员路由（公开查看，需要登录才能修改）
api_router.include_router(players.router, prefix="/players", tags=["球员"])

# 比赛路由（需要登录）
api_router.include_router(matches.router, prefix="/matches", tags=["比赛"])

# 比赛球员统计路由（需要登录）
api_router.include_router(match_players.router, prefix="/match-players", tags=["比赛球员统计"])

# 比赛预告/报名路由
api_router.include_router(match_notices.router, prefix="/notices", tags=["比赛预告报名"])

# 统计数据路由（公开）
api_router.include_router(stats.router, prefix="/stats", tags=["统计"])

# 世界杯预测路由（独立模块）
api_router.include_router(wc.router, prefix="/wc", tags=["世界杯预测"])

# AI 助手对话路由（SSE，需要登录）
api_router.include_router(chat.router, prefix="/chat", tags=["AI 助手"])

# 系统维护路由（备份等，X-Local-Token 鉴权）
api_router.include_router(system.router, prefix="/system", tags=["系统维护"])
