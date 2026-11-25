"""
app/config.py
=============
应用配置，使用 pydantic-settings 从环境变量加载。
所有 DB 连接串、端口、开关都走这里，避免硬编码。
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ------- 数据库 -------
    DATABASE_URL: str = (
        "postgresql+psycopg2://tradeaudit:tradeaudit_pwd@postgres:5432/tradeaudit"
    )

    # ------- Backend -------
    BACKEND_PORT: int = 8000
    APP_NAME: str = "Trade Risk Audit System - Demo"
    APP_VERSION: str = "0.1.0"

    # ------- CORS -------
    # 允许的前端 origin，开发期 Vite 默认 5173
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


# 单例
settings = Settings()
