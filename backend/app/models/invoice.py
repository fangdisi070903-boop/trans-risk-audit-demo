"""
app/models/invoice.py   发票表
对应 PROJECT_CONTEXT.md §4.1 之 invoice
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, Date, DateTime, Index, Integer, Numeric, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Invoice(Base):
    __tablename__ = "invoice"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    invoice_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    transaction_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    issue_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    issuer_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    receiver_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    tax_amount: Mapped[Optional[float]] = mapped_column(Numeric(18, 2), nullable=True)
    total_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        Index("ix_invoice_transaction_id", "transaction_id"),
    )
