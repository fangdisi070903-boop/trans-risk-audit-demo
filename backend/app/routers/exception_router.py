"""
app/routers/exception_router.py
===============================
异常查询路由：3 个端点（对齐 PROJECT_CONTEXT.md §6.6，按用户口径挂 /exceptions）。

  GET    /api/v1/exceptions              分页查询（batch_id / rule_id / risk_level / status / 时间范围）
  GET    /api/v1/exceptions/{id}         异常详情（规则 + 证据 + 关联单据 + 处置记录）
  PATCH  /api/v1/exceptions/{id}/status  更新处置状态（待核查 / 确认异常 / 误报 / 已整改）
"""
from datetime import date

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.exception_schema import (
    ExceptionDeleteResponse,
    ExceptionDetailResponse,
    ExceptionListResponse,
    ExceptionStatusPatchRequest,
    ExceptionStatusResponse,
)
from app.services.exception_service import (
    ExceptionNotFoundError,
    ExceptionValidationError,
    delete_exception,
    get_exception,
    list_exceptions,
    update_exception_status,
)

router = APIRouter(prefix="/exceptions", tags=["exceptions"])


def _err(status_code: int, code: int, msg: str) -> JSONResponse:
    """统一失败响应：code / message / data（msg 兼容既有前端）。"""
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "message": msg, "msg": msg, "data": None},
    )


@router.get("", response_model=ExceptionListResponse)
def get_exceptions(
    page: int = Query(default=1, description="页码，从 1 开始"),
    page_size: int = Query(default=20, description="每页条数，最大 100"),
    batch_id: Optional[int] = Query(default=None, description="检测任务 ID 筛选"),
    rule_id: Optional[int] = Query(default=None, description="规则编号筛选（1~12）"),
    risk_level: Optional[str] = Query(default=None, description="风险等级：HIGH / MEDIUM / LOW"),
    status: Optional[str] = Query(default=None, description="处置状态：待核查 / 确认异常 / 误报 / 已整改（也接受英文代码）"),
    date_from: Optional[date] = Query(default=None, description="命中时间起（按 anomaly.created_at）"),
    date_to: Optional[date] = Query(default=None, description="命中时间止（按 anomaly.created_at）"),
    db: Session = Depends(get_db),
):
    """GET /api/v1/exceptions —— 分页查询异常结果。"""
    try:
        data = list_exceptions(
            db,
            page=page,
            page_size=page_size,
            batch_id=batch_id,
            rule_id=rule_id,
            risk_level=risk_level,
            status=status,
            date_from=date_from,
            date_to=date_to,
        )
    except ExceptionValidationError as e:
        return _err(400, e.code, str(e))

    return ExceptionListResponse(code=0, message="ok", msg="ok", data=data)


@router.get("/{exception_id}", response_model=ExceptionDetailResponse)
def get_exception_detail(exception_id: int, db: Session = Depends(get_db)):
    """GET /api/v1/exceptions/{id} —— 异常详情（含证据字段对比与关联单据）。"""
    try:
        data = get_exception(db, exception_id)
    except ExceptionNotFoundError as e:
        return _err(404, 4001, str(e))

    return ExceptionDetailResponse(code=0, message="ok", msg="ok", data=data)


@router.patch("/{exception_id}/status", response_model=ExceptionStatusResponse)
def patch_exception_status(
    exception_id: int,
    payload: ExceptionStatusPatchRequest,
    db: Session = Depends(get_db),
):
    """PATCH /api/v1/exceptions/{id}/status —— 更新处置状态，记录处置人与备注。"""
    try:
        data = update_exception_status(
            db,
            exception_id,
            status=payload.status,
            assignee=payload.assignee,
            remark=payload.remark,
        )
    except ExceptionNotFoundError as e:
        db.rollback()
        return _err(404, 4001, str(e))
    except ExceptionValidationError as e:
        db.rollback()
        return _err(400, e.code, str(e))

    return ExceptionStatusResponse(code=0, message="ok", msg="ok", data=data)


@router.delete("/{exception_id}", response_model=ExceptionDeleteResponse)
def delete_exception_api(exception_id: int, db: Session = Depends(get_db)):
    """DELETE /api/v1/exceptions/{id} —— 彻底删除异常及其证据链。"""
    try:
        data = delete_exception(db, exception_id)
    except ExceptionNotFoundError as e:
        db.rollback()
        return _err(404, 4001, str(e))

    return ExceptionDeleteResponse(code=0, message="ok", msg="ok", data=data)
