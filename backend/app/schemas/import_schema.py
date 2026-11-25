"""
app/schemas/import_schema.py
============================
Excel 导入模块的 Pydantic 契约。
严格对齐 PROJECT_CONTEXT.md §6.2 ImportResultResponse。
"""
from typing import Optional, Any
from pydantic import BaseModel, ConfigDict, Field


class ImportErrorItem(BaseModel):
    """单条失败行的错误描述。"""
    row_num: int = Field(description="Excel 原始行号（从 1 开始，含表头）")
    field: str = Field(description="出错的字段名（DB 字段名，非 Excel 列名）")
    reason: str = Field(description="可读的错误原因")


class ImportResultData(BaseModel):
    """导入接口核心 data 契约。"""
    model_config = ConfigDict(from_attributes=True)

    data_type: str                     # 用户传入的 path param
    db_table: str                      # 实际落库表（customs → declaration）
    file_name: str                     # 原文件名
    row_count: int                     # 除去表头的总行数
    success_count: int
    error_count: int
    errors: list[ImportErrorItem] = Field(default_factory=list)
    skipped: int = 0
    import_task_id: Optional[int] = None
    audit_log_id: Optional[int] = None


class ImportResultResponse(BaseModel):
    """外层 code/data/msg 统一封装。"""
    code: int = 0
    data: Optional[ImportResultData] = None
    msg: str = "ok"


class ImportTaskListItem(BaseModel):
    import_task_id: int
    table_name: str
    file_name: str
    row_count: Optional[int] = None
    success_count: Optional[int] = None
    error_count: Optional[int] = None
    status: Optional[str] = None
    created_at: Optional[str] = None
