import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache
from pydantic import Field


# 动态确定 env 文件
def _get_env_file():
    """根据环境变量确定要加载的 .env 文件"""
    env = os.getenv("ENV", "dev")
    env_file = f".env.{env}"

    # 如果指定的环境文件不存在，尝试使用默认的 .env
    if not Path(env_file).exists():
        env_file = ".env"

    return env_file


class Settings(BaseSettings):
    # 环境配置
    ENV: str = Field(default="dev", description="运行环境")

    # 数据库配置 - 从环境变量读取（必需）
    DATABASE_URL: str = Field(..., description="数据库连接字符串")

    # JWT 配置 - 从环境变量读取（必需）
    SECRET_KEY: str = Field(..., description="JWT密钥，生产环境请使用强随机字符串")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # 应用配置
    APP_NAME: str = "Football Platform"
    DEBUG: bool = True

    # AI API 配置（世界杯预测模块，支持智谱等 OpenAI 兼容接口）
    AI_API_KEY: str = Field(default="", description="AI API key")
    AI_BASE_URL: str = Field(default="https://open.bigmodel.cn/api/paas/v4", description="AI API base URL")
    AI_MODEL: str = Field(default="glm-4", description="AI model name")

    # AI 助手对话（chat_service 经 MCP 调工具）
    FOOTBALL_MCP_URL: str = Field(default="http://127.0.0.1:8022/mcp", description="football-mcp server 地址")
    CHAT_HISTORY_LIMIT: int = Field(default=40, description="对话历史保留条数（含 system）")

    # 单机部署配置
    FRONTEND_DIST: str = Field(
        default="../frontend-pc/dist",
        description="前端构建产物目录（存在时由后端托管 SPA）；相对 backend-server 工作目录"
    )
    BACKUP_TOKEN: str = Field(
        default="",
        description="备份端点 X-Local-Token 鉴权值；为空则备份端点拒绝调用"
    )
    BACKUP_DIR: str = Field(default="./data/backups", description="SQLite 备份输出目录")
    BACKUP_KEEP: int = Field(default=30, description="保留备份份数")

    model_config = SettingsConfigDict(
        env_file=_get_env_file(),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"  # 忽略额外的环境变量
    )


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
