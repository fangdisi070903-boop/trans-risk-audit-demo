"""
app/models/approval.py   审批记录表
对应 PROJECT_CONTEXT.md §4.1 之 approval_record
注意：approve_date 允许 NULL —— 规则 12 就是检测 NULL。
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, Date, DateTime, Index, Integer, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ApprovalRecord(Base):
    __tablename__ = "approval_record"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contract_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    approval_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    approver: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    approve_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    decision: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    remark: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_approval_transaction_id", "transaction_id"),
        Index("ix_approval_contract_no", "contract_no"),
    )
