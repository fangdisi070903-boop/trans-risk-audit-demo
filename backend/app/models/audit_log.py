"""
app/models/audit_log.py   审计日志（最小空模型）
PROJECT_CONTEXT.md §1.2 排除审计日志 —— 本阶段只建空表。
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, DateTime, Index, Integer, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    action: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    target: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        Index("ix_audit_log_actor", "actor"),
        Index("ix_audit_log_created_at", "created_at"),
    )
