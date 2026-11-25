"""
app/main.py
===========
FastAPI 入口：
  1) 启动时 create_all
  2) 自动灌入 rule_def 12 条种子
  3) 立刻加 CORSMiddleware（§10.2 硬约束）
  4) 注册 /health 健康检查
  5) 后续 routers 陆续 include
"""
import logging

from contextlib import asynccontextmanager
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import engine, SessionLocal, Base  # noqa: F401 触发模型 import
from app.seed_rules import seed_rule_def
from app.routers import (
    detect_router,
    exception_router,
    import_router,
    report_router,
    rule_router,
    transaction_router,
)


# ---------- 生命周期（启动时建表 + 灌种子） ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = logging.getLogger("lifespan")
    logger.info("⏳ 正在初始化数据库...")
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("✅ 数据库表初始化完成")

        with SessionLocal() as db:
            inserted = seed_rule_def(db)
            if inserted:
                logger.info(f"✅ rule_def 种子已灌入：{inserted} 条")
            else:
                logger.info("ℹ️  rule_def 已有数据，跳过种子")
    except Exception as e:
        logger.error(f"❌ 数据库初始化失败: {e}")
        raise
    yield


# ---------- FastAPI 实例 ----------
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# ---------- CORS（第一天就加！见 §10.2） ----------
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Health Check ----------
@app.get("/health", tags=["health"])
async def health_check():
    """健康检查，供 Docker healthcheck 和 Dashboard 调用。"""
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


# ---------- API v1 路由 ----------
# 统一在 /api/v1 前缀下挂业务路由（§6.1 约定）
api_v1 = APIRouter(prefix="/api/v1")
api_v1.include_router(import_router.router)
api_v1.include_router(rule_router.router)
api_v1.include_router(detect_router.router)
api_v1.include_router(exception_router.router)
api_v1.include_router(report_router.router)
api_v1.include_router(transaction_router.router)
# 后续陆续 include：stats

app.include_router(api_v1)


# ---------- 占位根路径 ----------
@app.get("/", tags=["root"])
async def root():
    return {
        "message": "Trade Risk Audit System - Demo Backend",
        "docs": "/docs",
        "health": "/health",
        "api": "/api/v1/",
    }
