"""
app/models/anomaly.py   异常记录（父表，先写）
对应 PROJECT_CONTEXT.md §4.2 之 anomaly
注意：处置字段全部内联在这张表（status / assignee / resolved_at / remark），
      **不**独立建处置记录表，避免与 context 冲突。
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKeyConstraint, Index, Integer, JSON, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Anomaly(Base):
    __tablename__ = "anomaly"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rule_id: Mapped[int] = mapped_column(Integer, nullable=False)
    transaction_id: Mapped[str] = mapped_column(String(64), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    detail_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    assignee: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    remark: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["batch_id"], ["detection_batch.id"],
            name="fk_anomaly_batch_id",
        ),
        ForeignKeyConstraint(
            ["rule_id"], ["rule_def.id"],
            name="fk_anomaly_rule_id",
        ),
        CheckConstraint(
            "status IN ('pending','verified','closed','false_positive')",
            name="ck_anomaly_status",
        ),
        CheckConstraint(
            "risk_level IN ('HIGH','MEDIUM','LOW')",
            name="ck_anomaly_risk_level",
        ),
        Index("ix_anomaly_batch_id", "batch_id"),
        Index("ix_anomaly_rule_id", "rule_id"),
        Index("ix_anomaly_transaction_id", "transaction_id"),
        Index("ix_anomaly_status", "status"),
        Index("ix_anomaly_risk_level", "risk_level"),
        Index("ix_anomaly_rule_status", "rule_id", "status"),
    )
