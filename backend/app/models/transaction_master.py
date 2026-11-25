"""
app/models/transaction_master.py   交易主表
对应 PROJECT_CONTEXT.md §4.3 之 transaction_master
规则引擎的主力查表 —— 六表导入后跑一次聚合就生成这张表。
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    Boolean, Date, DateTime, Index, Numeric, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class TransactionMaster(Base):
    __tablename__ = "transaction_master"

    transaction_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    transaction_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    start_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    total_amount: Mapped[Optional[float]] = mapped_column(Numeric(18, 2), nullable=True)
    currency: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    customer: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    supplier: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # 六流标记
    has_contract: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_declaration: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_logistics: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_payment: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_invoice: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # 聚合计算结果
    gross_margin_pct: Mapped[Optional[float]] = mapped_column(Numeric(10, 4), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        Index("ix_txn_master_customer", "customer"),
        Index("ix_txn_master_transaction_type", "transaction_type"),
    )
