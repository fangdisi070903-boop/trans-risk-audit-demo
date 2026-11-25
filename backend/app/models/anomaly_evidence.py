"""
app/models/anomaly_evidence.py   异常证据链（子表，后写）
对应 PROJECT_CONTEXT.md §4.2 之 anomaly_evidence
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKeyConstraint, Index, Integer, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AnomalyEvidence(Base):
    __tablename__ = "anomaly_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    anomaly_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_table: Mapped[str] = mapped_column(String(32), nullable=False)
    source_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    field_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    field_value: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_abnormal: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["anomaly_id"], ["anomaly.id"],
            name="fk_evidence_anomaly_id",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "source_table IN ('contract','declaration','payment','logistics','invoice','approval')",
            name="ck_evidence_source_table",
        ),
        Index("ix_evidence_anomaly_id", "anomaly_id"),
        Index("ix_evidence_source", "source_table", "source_id"),
    )
