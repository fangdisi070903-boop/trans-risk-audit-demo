"""
app/models/declaration.py   报关表
对应 PROJECT_CONTEXT.md §4.1 之 declaration
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, CheckConstraint, Date, DateTime, ForeignKeyConstraint, Index, Integer, Numeric, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Declaration(Base):
    __tablename__ = "declaration"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    declaration_no: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    transaction_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    contract_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    customs_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    trade_country: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    customs_currency: Mapped[str] = mapped_column(String(8), nullable=False)
    declaration_amount: Mapped[float] = mapped_column(Numeric(18, 2), nullable=False)
    direction: Mapped[Optional[str]] = mapped_column(String(8), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["contract_no"], ["contract.contract_no"],
            name="fk_declaration_contract_no",
        ),
        CheckConstraint("direction IN ('import', 'export')", name="ck_declaration_direction"),
        Index("ix_declaration_transaction_id", "transaction_id"),
        Index("ix_declaration_contract_no", "contract_no"),
        Index("ix_declaration_customs_date", "customs_date"),
    )
