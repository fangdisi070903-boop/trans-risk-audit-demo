"""
app/models/import_task.py   导入任务表
对应 PROJECT_CONTEXT.md §4.3 之 import_task
"""
from datetime import datetime

from typing import Optional
from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, Integer, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ImportTask(Base):
    __tablename__ = "import_task"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    table_name: Mapped[str] = mapped_column(String(32), nullable=False)
    file_name: Mapped[str] = mapped_column(String(256), nullable=False)
    row_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    success_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','done','done_with_errors','failed')",
            name="ck_import_status",
        ),
    )
