"""
app/models/detection_batch.py   检测批次表
对应 PROJECT_CONTEXT.md §4.2 之 detection_batch
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, Integer, JSON, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class DetectionBatch(Base):
    __tablename__ = "detection_batch"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    triggered_by: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, default="manual")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    total_transactions: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    hit_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rules_executed: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    __table_args__ = (
        CheckConstraint(
            "status IN ('running','success','failed')", name="ck_batch_status"
        ),
    )
