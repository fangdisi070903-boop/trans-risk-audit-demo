"""
app/schemas/exception_schema.py
===============================
异常查询模块的 Pydantic 契约。

对齐：
  - PROJECT_CONTEXT.md §6.6 异常清单（本阶段按用户口径落地为 /exceptions）
  - §6.1 统一响应：额外保留 msg 字段，兼容既有前端；新前端请读 message

状态枚举（存储码 ↔ 中文）
  pending        → 待核查
  verified       → 确认异常
  false_positive → 误报
  closed         → 已整改
"""
from datetime import datetime

from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field, field_serializer

from app.timeutil import to_local


# ---------- 状态枚举 ----------
STATUS_LABELS: dict[str, str] = {
    "pending": "待核查",
    "verified": "确认异常",
    "false_positive": "误报",
    "closed": "已整改",
}


# ---------- 规则信息 ----------
class ExceptionRuleInfo(BaseModel):
    """命中规则信息（rule_def 快照）。"""
    rule_id: int
    rule_code: str
    rule_name: str
    category: str = Field(description="维度代码：DOC_CHECK / TIME_CHECK / LOOP_CHECK / COUNTERPARTY / PROFIT / TRACE")
    category_label: str = Field(description="维度中文名")
    risk_level: str = Field(description="风险等级：HIGH / MEDIUM / LOW")
    threshold_json: dict = Field(default_factory=dict, description="阈值配置")
    enabled: bool = True
    suggestion: Optional[str] = Field(default=None, description="建议核查动作")


# ---------- 证据 ----------
class ExceptionEvidenceItem(BaseModel):
    """证据字段（含「期望 vs 实际」对比说明）。"""
    id: int = Field(default=0, description="anomaly_evidence.id；0 表示来自 detail_json 兜底")
    source_table: str = Field(description="来源表：contract / declaration / payment / logistics / invoice / approval")
    source_id: int = Field(description="来源记录 id；0 表示查无记录")
    source_no: Optional[str] = Field(default=None, description="来源单号，便于展示")
    field_name: Optional[str] = Field(default=None, description="高亮字段名")
    field_value: Optional[str] = Field(default=None, description="字段值")
    is_abnormal: bool = Field(default=False, description="是否异常字段（前端红色高亮）")
    description: Optional[str] = Field(default=None, description="字段对比说明")


# ---------- 关联单据 ----------
class RelatedDocuments(BaseModel):
    """按 transaction_id 关联的六流单据（已序列化为可直出 JSON 的字典）。"""
    contracts: list[dict[str, Any]] = Field(default_factory=list)
    declarations: list[dict[str, Any]] = Field(default_factory=list)
    logistics: list[dict[str, Any]] = Field(default_factory=list)
    payments: list[dict[str, Any]] = Field(default_factory=list)
    invoices: list[dict[str, Any]] = Field(default_factory=list)
    approvals: list[dict[str, Any]] = Field(default_factory=list)


# ---------- 处置记录 ----------
class DispositionRecord(BaseModel):
    """一次处置操作（落 audit_log，action='exception_status'）。"""
    log_id: int
    actor: Optional[str] = None
    from_status: str
    from_status_label: str
    to_status: str
    to_status_label: str
    assignee: Optional[str] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None

    @field_serializer("created_at")
    def _serialize_local_dt(self, value: Optional[datetime]) -> Optional[str]:
        local = to_local(value)
        return local.isoformat() if local else None


# ---------- 列表 ----------
class ExceptionListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    batch_id: int = Field(description="检测任务 ID")
    transaction_id: str
    rule_id: int
    rule_code: str
    rule_name: str
    category: str
    category_label: str
    risk_level: str
    status: str
    status_label: str
    summary: Optional[str] = None
    assignee: Optional[str] = None
    resolved_at: Optional[datetime] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    evidence_count: int = 0

    @field_serializer("created_at", "resolved_at")
    def _serialize_local_dt(self, value: Optional[datetime]) -> Optional[str]:
        local = to_local(value)
        return local.isoformat() if local else None


class ExceptionListData(BaseModel):
    items: list[ExceptionListItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


class ExceptionListResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    msg: str = "ok"          # 兼容 §6.1 既有字段
    data: Optional[ExceptionListData] = None


# ---------- 详情 ----------
class ExceptionDetailData(BaseModel):
    id: int
    batch_id: int
    transaction_id: str
    rule: ExceptionRuleInfo
    rule_id: int
    rule_code: str
    rule_name: str
    category: str
    category_label: str
    risk_level: str
    summary: Optional[str] = None
    suggestion: Optional[str] = None
    status: str
    status_label: str
    assignee: Optional[str] = None
    resolved_at: Optional[datetime] = None
    remark: Optional[str] = None
    created_at: Optional[datetime] = None
    evidence: list[ExceptionEvidenceItem] = Field(default_factory=list)
    related_documents: RelatedDocuments = Field(default_factory=RelatedDocuments)
    disposition_records: list[DispositionRecord] = Field(default_factory=list)

    @field_serializer("created_at", "resolved_at")
    def _serialize_local_dt(self, value: Optional[datetime]) -> Optional[str]:
        local = to_local(value)
        return local.isoformat() if local else None


class ExceptionDetailResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    msg: str = "ok"
    data: Optional[ExceptionDetailData] = None


# ---------- 状态更新 ----------
class ExceptionStatusPatchRequest(BaseModel):
    """
    PATCH /exceptions/{id}/status 请求体。
    status 同时接受中文（待核查/确认异常/误报/已整改）与英文代码。
    """
    status: str = Field(description="处置状态：待核查 / 确认异常 / 误报 / 已整改")
    assignee: Optional[str] = Field(default=None, description="处置人")
    remark: Optional[str] = Field(default=None, description="处置备注")


class ExceptionStatusData(BaseModel):
    id: int
    transaction_id: str
    previous_status: str
    previous_status_label: str
    status: str
    status_label: str
    assignee: Optional[str] = None
    remark: Optional[str] = None
    resolved_at: Optional[datetime] = None
    changed: bool = True

    @field_serializer("resolved_at")
    def _serialize_local_dt(self, value: Optional[datetime]) -> Optional[str]:
        local = to_local(value)
        return local.isoformat() if local else None


class ExceptionStatusResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    msg: str = "ok"
    data: Optional[ExceptionStatusData] = None


class ExceptionDeleteData(BaseModel):
    """删除结果：同步清理的证据条数。"""
    id: int
    transaction_id: str
    deleted_evidence: int = Field(description="随异常一并删除的证据条数")


class ExceptionDeleteResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    msg: str = "ok"
    data: Optional[ExceptionDeleteData] = None
