from contextlib import asynccontextmanager
import logging
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse
from pydantic import ValidationError
from app.api import api_router
from app.core.config import settings
from app.core.exceptions import (
    business_exception_handler,
    general_exception_handler,
    validation_exception_handler
)
from app.service.exceptions import BusinessException
from app.core.db_init import init_database

logger = logging.getLogger(__name__)

# 前端构建产物目录（存在时由后端托管 SPA，单机部署形态）
_DIST = Path(settings.FRONTEND_DIST)
if not _DIST.is_absolute():
    _DIST = Path(__file__).resolve().parent / _DIST


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时执行
    logger.info("Starting Football Platform API...")
    try:
        init_database()
        logger.info("Database initialization completed")
    except Exception as e:
        logger.error(f"Database initialization failed: {e}")
        # 数据库初始化失败不阻止应用启动
        # 因为数据库可能已经存在或者应用会稍后重试连接

    yield

    # 关闭时执行（可选）
    logger.info("Shutting down Football Platform API...")


app = FastAPI(
    title="Football Platform API",
    description="足球球队数据管理平台 API",
    version="2.1.0",
    lifespan=lifespan
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册异常处理器
app.add_exception_handler(BusinessException, business_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, general_exception_handler)

# 注册路由
app.include_router(api_router, prefix="/api")


@app.get("/")
async def root():
    if _DIST.exists():
        return FileResponse(_DIST / "index.html", headers={"Cache-Control": "no-cache"})
    return {"message": "Football Platform API", "version": app.version}


@app.get("/health")
async def health():
    return {"status": "healthy"}


# SPA 托管：dist 存在时，除 /api 与已注册路由外全部回落 index.html
# 注意：此路由注册在最后，/api/*、/docs、/health 等已注册路由优先匹配
if _DIST.exists():
    logger.info(f"Serving frontend from {_DIST}")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="Not Found")
        target = _DIST / full_path
        if full_path and target.is_file():
            if "/assets/" in f"/{full_path}":
                # vite 构建的带 hash 资源，可长缓存
                return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"})
            return FileResponse(target, headers={"Cache-Control": "no-cache"})
        return FileResponse(_DIST / "index.html", headers={"Cache-Control": "no-cache"})
