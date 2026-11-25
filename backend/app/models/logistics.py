"""
app/models/logistics.py   物流表
对应 PROJECT_CONTEXT.md §4.1 之 logistics
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, Date, DateTime, Index, Integer, String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Logistics(Base):
    __tablename__ = "logistics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    transaction_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    shipment_no: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    origin_port: Mapped[str] = mapped_column(String(128), nullable=False)
    dest_port: Mapped[str] = mapped_column(String(128), nullable=False)
    ship_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    arrival_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    transport_mode: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        Index("ix_logistics_transaction_id", "transaction_id"),
        Index("ix_logistics_origin_port", "origin_port"),
        Index("ix_logistics_dest_port", "dest_port"),
    )
