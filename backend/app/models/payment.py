"""
app/models/payment.py   资金表
对应 PROJECT_CONTEXT.md §4.1 之 payment
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, CheckConstraint, Date, DateTime, Index, Integer, Numeric, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Payment(Base):
    __tablename__ = "payment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contract_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    payment_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    payment_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    payer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    payee_name: Mapped[str] = mapped_column(String(128), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    payment_method: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        CheckConstraint("direction IN ('pay', 'receive')", name="ck_payment_direction"),
        Index("ix_payment_transaction_id", "transaction_id"),
        Index("ix_payment_contract_no", "contract_no"),
        Index("ix_payment_payer_name", "payer_name"),
        Index("ix_payment_payee_name", "payee_name"),
        Index("ix_payment_payment_date", "payment_date"),
    )
