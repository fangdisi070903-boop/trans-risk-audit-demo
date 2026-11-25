"""
app/models/contract.py   合同表
对应 PROJECT_CONTEXT.md §4.1 之 contract
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, Index, Integer, Numeric, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Contract(Base):
    __tablename__ = "contract"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    contract_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    transaction_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contract_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_country: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    supplier_name: Mapped[str] = mapped_column(String(128), nullable=False)
    supplier_country: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    product_desc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="approved"
    )
    # 软删除标记：台账/界面不再展示，底稿数据仍保留
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        Index("ix_contract_transaction_id", "transaction_id"),
        Index("ix_contract_contract_date", "contract_date"),
        Index("ix_contract_customer_name", "customer_name"),
        Index("ix_contract_is_deleted", "is_deleted"),
    )
