"""
app/routers/transaction_router.py
=================================
交易查询路由（底稿台账）。

  GET /api/v1/transactions
      分页查询合同台账，支持按合同号 / 交易单号模糊搜索；
      返回合同基本信息 + 关联异常数 + 是否异常。
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.transaction_schema import (
    TransactionAnomalyListResponse,
    TransactionDetailsResponse,
    TransactionListResponse,
)
from app.services.transaction_service import (
    delete_transaction,
    get_transaction_details,
    get_transaction_exceptions,
    list_transactions,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionListResponse)
def get_transactions(
    page: int = Query(default=1, description="页码，从 1 开始"),
    page_size: int = Query(default=20, description="每页条数，最大 100"),
    keyword: Optional[str] = Query(default=None, description="合同号 / 交易单号模糊搜索"),
    db: Session = Depends(get_db),
):
    """GET /api/v1/transactions —— 交易台账分页查询。"""
    data = list_transactions(db, page=page, page_size=page_size, keyword=keyword)
    return TransactionListResponse(code=0, message="ok", msg="ok", data=data)


@router.get("/{contract_id}/exceptions", response_model=TransactionAnomalyListResponse)
def get_transaction_exceptions_api(contract_id: int, db: Session = Depends(get_db)):
    """GET /api/v1/transactions/{id}/exceptions —— 该交易关联的异常清单。"""
    data = get_transaction_exceptions(db, contract_id)
    if data is None:
        return JSONResponse(
            status_code=404,
            content={
                "code": 4004,
                "message": f"交易不存在：{contract_id}",
                "msg": f"交易不存在：{contract_id}",
                "data": None,
            },
        )
    return TransactionAnomalyListResponse(code=0, message="ok", msg="ok", data=data)


@router.get("/{contract_id}/details", response_model=TransactionDetailsResponse)
def get_transaction_details_api(contract_id: int, db: Session = Depends(get_db)):
    """GET /api/v1/transactions/{id}/details —— 交易全貌（合同 + 五类单据）。"""
    data = get_transaction_details(db, contract_id)
    if data is None:
        return JSONResponse(
            status_code=404,
            content={
                "code": 4004,
                "message": f"交易不存在：{contract_id}",
                "msg": f"交易不存在：{contract_id}",
                "data": None,
            },
        )
    return TransactionDetailsResponse(code=0, message="ok", msg="ok", data=data)


@router.delete("/{contract_id}")
def remove_transaction(contract_id: int, db: Session = Depends(get_db)):
    """DELETE /api/v1/transactions/{id} —— 删除单条交易（同步清理其异常记录）。"""
    result = delete_transaction(db, contract_id)
    if result is None:
        return JSONResponse(
            status_code=404,
            content={
                "code": 4004,
                "message": f"交易不存在：{contract_id}",
                "msg": f"交易不存在：{contract_id}",
                "data": None,
            },
        )
    return {"code": 0, "message": "ok", "msg": "ok", "data": result}
