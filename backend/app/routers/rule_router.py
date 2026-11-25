"""
app/routers/rule_router.py
==========================
规则配置路由：2 个端点。
严格对齐 PROJECT_CONTEXT.md §6.4（阶段 2：PUT → PATCH）。
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.rule_schema import (
    RuleDetailResponse,
    RuleListData,
    RuleListResponse,
    RulePatchRequest,
)
from app.services.rule_service import (
    RuleNotFoundError,
    RuleValidationError,
    list_rules,
    update_rule,
)

router = APIRouter(prefix="/rules", tags=["rules"])


def _err(status_code: int, code: int, msg: str) -> JSONResponse:
    """统一失败响应（§6.1：{"code": 4001, "data": null, "msg": "..."}）。"""
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "data": None, "msg": msg},
    )


@router.get("", response_model=RuleListResponse)
def get_rules(
    category: Optional[str] = Query(default=None, description="维度筛选：DOC_CHECK / TIME_CHECK / LOOP_CHECK / COUNTERPARTY / PROFIT / TRACE"),
    enabled: Optional[bool] = Query(default=None, description="按启用状态筛选"),
    risk_level: Optional[str] = Query(default=None, description="风险等级筛选：HIGH / MEDIUM / LOW"),
    db: Session = Depends(get_db),
):
    """
    GET /api/v1/rules
    返回全部规则（默认 12 条），按 id 升序。
    字段：规则编号 / 名称 / 维度 / 风险等级 / 阈值 / 启用状态 / 说明。
    """
    try:
        items = list_rules(db, category=category, enabled=enabled, risk_level=risk_level)
    except RuleValidationError as e:
        return _err(400, e.code, str(e))

    return RuleListResponse(code=0, data=RuleListData(items=items, total=len(items)), msg="ok")


@router.patch("/{rule_id}", response_model=RuleDetailResponse)
def patch_rule(
    rule_id: int,
    payload: RulePatchRequest,
    db: Session = Depends(get_db),
):
    """
    PATCH /api/v1/rules/{rule_id}
    只传要改的字段：{"enabled": false} 或 {"threshold_json": {"gross_margin_pct": 0.5}}。
    threshold_json 走合并语义，未传的 key 保持原值；每次更新写一条 audit_log。
    """
    changes = payload.model_dump(exclude_unset=True)

    try:
        item = update_rule(db, rule_id, changes)
    except RuleNotFoundError as e:
        db.rollback()
        return _err(404, 4001, str(e))
    except RuleValidationError as e:
        db.rollback()
        return _err(400, e.code, str(e))

    return RuleDetailResponse(code=0, data=item, msg="ok")
