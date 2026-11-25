"""
app/schemas/detect_schema.py
============================
检测执行模块契约，严格对齐 PROJECT_CONTEXT.md §6.5（阶段 3）。
"""
from datetime import date, datetime

from typing import Optional
from pydantic import BaseModel, Field, field_serializer

from app.timeutil import to_local


class DetectRequest(BaseModel):
    """POST /detect 请求体"""

    date_from: date = Field(description="数据时间范围起（含）")
    date_to: date = Field(description="数据时间范围止（含）")
    rule_ids: Optional[list[int]] = Field(
        default=None,
        description="要执行的规则编号列表；不传 = 全部已启用规则",
    )


class RuleHitStat(BaseModel):
    """单条规则的命中统计"""
    rule_id: int
    rule_code: str
    rule_name: str
    hit_count: int = 0


class SkippedRule(BaseModel):
    """被跳过的规则及原因"""
    rule_id: int
    reason: str


class DetectResultData(BaseModel):
    batch_id: int = Field(description="检测任务 ID（detection_batch.id）")
    status: str = Field(description="running / success / failed")
    date_from: date
    date_to: date
    total_hits: int = Field(default=0, description="命中总数")
    rule_hit_counts: list[RuleHitStat] = Field(default_factory=list, description="各规则命中数")
    transaction_count: int = Field(default=0, description="覆盖的业务对象数（transaction_id 去重）")
    skipped_rules: list[SkippedRule] = Field(default_factory=list)
    duration_ms: int = 0
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None

    @field_serializer("started_at", "finished_at")
    def _serialize_local_dt(self, value: Optional[datetime]) -> Optional[str]:
        local = to_local(value)
        return local.isoformat() if local else None


class DetectResponse(BaseModel):
    code: int = 0
    data: Optional[DetectResultData] = None
    msg: str = "ok"
