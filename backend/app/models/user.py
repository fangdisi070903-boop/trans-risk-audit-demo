"""
app/models/user.py   用户表（最小空模型）
PROJECT_CONTEXT.md §1.2 明确排除认证/权限 —— 本阶段只建空表，
字段极少，后续若引入登录再扩展。
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, Boolean, DateTime, Integer, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, unique=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
