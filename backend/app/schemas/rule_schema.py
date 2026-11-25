"""
app/schemas/rule_schema.py
==========================
规则配置模块的 Pydantic 契约。
严格对齐 PROJECT_CONTEXT.md §6.4（阶段 2 修订：PUT → PATCH + category_label）。
"""
from datetime import datetime

from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class RuleItem(BaseModel):
    """单条规则的对外视图。"""
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="规则编号（DB 主键，1~12 固定）")
    rule_code: str = Field(description="规则编码，如 LOW_GROSS_MARGIN")
    rule_name: str = Field(description="规则名称（中文）")
    category: str = Field(description="规则维度底层代码：DOC_CHECK / TIME_CHECK / LOOP_CHECK / COUNTERPARTY / PROFIT / TRACE")
    category_label: str = Field(description="规则维度中文名：单证勾稽 / 时序校验 / 路径闭环 / 对手方画像 / 收益结构 / 留痕核验")
    risk_level: str = Field(description="风险等级：HIGH / MEDIUM / LOW")
    threshold_json: dict = Field(default_factory=dict, description="阈值 JSON，如 {\"gross_margin_pct\": 0.6}")
    enabled: bool = Field(description="启用状态")
    description: Optional[str] = Field(default=None, description="规则说明")
    suggestion: Optional[str] = Field(default=None, description="建议核查动作")
    handler_class: str = Field(description="Python 处理类路径")
    created_at: Optional[datetime] = None


class RuleListData(BaseModel):
    """GET /rules 的 data 包装（§6.1 列表结构）。"""
    items: list[RuleItem] = Field(default_factory=list)
    total: int = 0


class RuleListResponse(BaseModel):
    code: int = 0
    data: Optional[RuleListData] = None
    msg: str = "ok"


class RuleDetailResponse(BaseModel):
    code: int = 0
    data: Optional[RuleItem] = None
    msg: str = "ok"


class RulePatchRequest(BaseModel):
    """
    PATCH /rules/{rule_id} 请求体：所有字段均可选。
    未传字段保持原值；threshold_json 走 **合并** 语义（只改传入的 key）。
    """
    enabled: Optional[bool] = Field(default=None, description="启用 / 禁用")
    threshold_json: Optional[dict] = Field(default=None, description="阈值（与已有阈值合并，只覆盖传入的 key）")
    risk_level: Optional[str] = Field(default=None, description="风险等级：HIGH / MEDIUM / LOW")
    suggestion: Optional[str] = Field(default=None, description="建议核查动作")
