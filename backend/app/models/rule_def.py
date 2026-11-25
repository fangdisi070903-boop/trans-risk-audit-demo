"""
app/models/rule_def.py   规则定义表（12 条 Demo 规则）
对应 PROJECT_CONTEXT.md §4.2 之 rule_def
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Index, Integer, JSON, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class RuleDef(Base):
    __tablename__ = "rule_def"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # 1 ~ 12，固定
    rule_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    rule_name: Mapped[str] = mapped_column(String(128), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(8), nullable=False)
    threshold_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handler_class: Mapped[str] = mapped_column(String(128), nullable=False)
    suggestion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        CheckConstraint("risk_level IN ('HIGH','MEDIUM','LOW')", name="ck_rule_def_risk_level"),
        Index("ix_rule_def_enabled", "enabled"),
        Index("ix_rule_def_category", "category"),
    )
