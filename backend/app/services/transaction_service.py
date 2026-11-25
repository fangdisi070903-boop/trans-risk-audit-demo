"""
app/services/transaction_service.py
===================================
交易查询服务（GET /api/v1/transactions）。

职责
  1) 以 contract 为台账主表分页查询，支持按合同号 / 交易单号模糊搜索
  2) 批量统计每个 transaction_id 关联的异常条数（避免 N+1 查询）
  3) 输出合同基本信息 + 是否异常标记
"""
from datetime import date
from typing import Optional

import json

from sqlalchemy import distinct, func, or_
from sqlalchemy.orm import Session

from app.models.anomaly import Anomaly
from app.models.anomaly_evidence import AnomalyEvidence
from app.models.approval import ApprovalRecord
from app.models.audit_log import AuditLog
from app.models.contract import Contract
from app.models.declaration import Declaration
from app.models.invoice import Invoice
from app.models.logistics import Logistics
from app.models.payment import Payment
from app.models.rule_def import RuleDef
from app.schemas.transaction_schema import (
    ApprovalInfo,
    ContractInfo,
    DeclarationInfo,
    InvoiceInfo,
    LogisticsInfo,
    PaymentInfo,
    TransactionAnomalyItem,
    TransactionAnomalyListData,
    TransactionDetailsData,
    TransactionListData,
    TransactionListItem,
)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def list_transactions(
    db: Session,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    keyword: Optional[str] = None,
) -> TransactionListData:
    """分页查询交易台账（按签订日期倒序）。"""
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = min(max(1, int(page_size)), MAX_PAGE_SIZE)
    except (TypeError, ValueError):
        page_size = DEFAULT_PAGE_SIZE

    q = db.query(Contract).filter(Contract.is_deleted.is_(False))
    kw = (keyword or "").strip()
    if kw:
        like = f"%{kw}%"
        # SQLite / PostgreSQL 均支持 ilike（中文按 LIKE 精确匹配子串）
        q = q.filter(or_(
            Contract.contract_no.ilike(like),
            Contract.transaction_id.ilike(like),
        ))

    total = q.count()
    rows = (
        q.order_by(Contract.contract_date.desc(), Contract.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    txids = [c.transaction_id for c in rows if c.transaction_id]
    anomaly_counts: dict[str, int] = {}
    if txids:
        # 同一规则多次检测只算 1 类异常，避免重复执行检测把数量翻倍
        anomaly_counts = dict(
            db.query(Anomaly.transaction_id, func.count(distinct(Anomaly.rule_id)))
            .filter(Anomaly.transaction_id.in_(txids))
            .group_by(Anomaly.transaction_id)
            .all()
        )

    items = [
        TransactionListItem(
            id=c.id,
            contract_no=c.contract_no,
            transaction_id=c.transaction_id,
            customer_name=c.customer_name,
            amount=float(c.amount or 0),
            currency=c.currency,
            contract_date=c.contract_date,
            approval_status=c.approval_status or "approved",
            anomaly_count=anomaly_counts.get(c.transaction_id or "", 0),
            is_abnormal=anomaly_counts.get(c.transaction_id or "", 0) > 0,
        )
        for c in rows
    ]

    return TransactionListData(items=items, total=total, page=page, page_size=page_size)


# ============================================================
# 穿透核查：关联异常 / 原始单据全貌
# ============================================================

def _get_active_contract(db: Session, contract_id: int) -> Optional[Contract]:
    """取未软删除的合同；不存在返回 None。"""
    contract = db.get(Contract, contract_id)
    if contract is None or contract.is_deleted:
        return None
    return contract


def _anomaly_txid(contract: Contract) -> Optional[str]:
    """异常表按 transaction_id 关联；缺失时回退合同号（与规则引擎口径一致）。"""
    return contract.transaction_id or contract.contract_no


def get_transaction_exceptions(
    db: Session, contract_id: int
) -> Optional[TransactionAnomalyListData]:
    """GET /transactions/{id}/exceptions —— 关联任务下该交易的全部异常。"""
    contract = _get_active_contract(db, contract_id)
    if contract is None:
        return None

    txid = _anomaly_txid(contract)
    if not txid:
        return TransactionAnomalyListData(items=[], total=0)

    rows = (
        db.query(Anomaly, RuleDef)
        .join(RuleDef, RuleDef.id == Anomaly.rule_id)
        .filter(Anomaly.transaction_id == txid)
        .order_by(Anomaly.created_at.desc(), Anomaly.id.desc())
        .all()
    )

    items = [
        TransactionAnomalyItem(
            id=a.id,
            rule_id=a.rule_id,
            rule_code=r.rule_code,
            rule_name=r.rule_name,
            category=r.category,
            risk_level=a.risk_level,
            status=a.status,
            summary=a.summary,
            created_at=a.created_at,
        )
        for a, r in rows
    ]
    return TransactionAnomalyListData(items=items, total=len(items))


def get_transaction_details(
    db: Session, contract_id: int
) -> Optional[TransactionDetailsData]:
    """GET /transactions/{id}/details —— 合同 + 五类原始单据 + 异常数。"""
    contract = _get_active_contract(db, contract_id)
    if contract is None:
        return None

    txid = contract.transaction_id
    contract_no = contract.contract_no

    # 报关 / 资金 / 审批：transaction_id 优先，兼容仅填合同号的历史数据
    def by_tx_or_contract(model):
        conds = []
        if txid:
            conds.append(model.transaction_id == txid)
        if contract_no:
            conds.append(model.contract_no == contract_no)
        if not conds:
            return []
        q = db.query(model)
        return q.filter(or_(*conds)).all() if len(conds) > 1 else q.filter(conds[0]).all()

    declarations = sorted(
        by_tx_or_contract(Declaration),
        key=lambda d: d.customs_date or date.min, reverse=True,
    )
    payments = sorted(
        by_tx_or_contract(Payment),
        key=lambda p: p.payment_date or date.min, reverse=True,
    )
    approvals = sorted(
        by_tx_or_contract(ApprovalRecord),
        key=lambda a: a.approve_date or date.min, reverse=True,
    )

    logistics = (
        sorted(
            db.query(Logistics).filter(Logistics.transaction_id == txid).all(),
            key=lambda l: l.ship_date or date.min, reverse=True,
        )
        if txid else []
    )
    invoices = (
        sorted(
            db.query(Invoice).filter(Invoice.transaction_id == txid).all(),
            key=lambda i: i.issue_date or date.min, reverse=True,
        )
        if txid else []
    )

    anomaly_count = 0
    if txid or contract_no:
        anomaly_count = (
            db.query(func.count(distinct(Anomaly.rule_id)))
            .filter(Anomaly.transaction_id == _anomaly_txid(contract))
            .scalar()
        ) or 0

    return TransactionDetailsData(
        contract=ContractInfo(
            id=contract.id,
            contract_no=contract.contract_no,
            transaction_id=contract.transaction_id,
            contract_date=contract.contract_date,
            customer_name=contract.customer_name,
            customer_country=contract.customer_country,
            supplier_name=contract.supplier_name,
            supplier_country=contract.supplier_country,
            amount=float(contract.amount or 0),
            currency=contract.currency,
            product_desc=contract.product_desc,
            approval_status=contract.approval_status or "approved",
            created_at=contract.created_at,
        ),
        declarations=[
            DeclarationInfo(
                id=d.id, declaration_no=d.declaration_no,
                transaction_id=d.transaction_id, contract_no=d.contract_no,
                customs_date=d.customs_date, trade_country=d.trade_country,
                customs_currency=d.customs_currency,
                declaration_amount=float(d.declaration_amount or 0),
                direction=d.direction,
            )
            for d in declarations
        ],
        logistics=[
            LogisticsInfo(
                id=l.id, transaction_id=l.transaction_id,
                shipment_no=l.shipment_no, origin_port=l.origin_port,
                dest_port=l.dest_port, ship_date=l.ship_date,
                arrival_date=l.arrival_date, transport_mode=l.transport_mode,
            )
            for l in logistics
        ],
        payments=[
            PaymentInfo(
                id=p.id, transaction_id=p.transaction_id,
                contract_no=p.contract_no, payment_no=p.payment_no,
                payment_date=p.payment_date, direction=p.direction,
                payer_name=p.payer_name, payee_name=p.payee_name,
                amount=float(p.amount or 0), currency=p.currency,
                payment_method=p.payment_method,
            )
            for p in payments
        ],
        invoices=[
            InvoiceInfo(
                id=i.id, invoice_no=i.invoice_no,
                transaction_id=i.transaction_id, issue_date=i.issue_date,
                issuer_name=i.issuer_name, receiver_name=i.receiver_name,
                amount=float(i.amount or 0),
                tax_amount=float(i.tax_amount) if i.tax_amount is not None else None,
                total_amount=float(i.total_amount or 0),
            )
            for i in invoices
        ],
        approvals=[
            ApprovalInfo(
                id=a.id, transaction_id=a.transaction_id,
                contract_no=a.contract_no, approval_type=a.approval_type,
                approver=a.approver, approve_date=a.approve_date,
                decision=a.decision, remark=a.remark,
            )
            for a in approvals
        ],
        anomaly_count=anomaly_count,
    )


def delete_transaction(db: Session, contract_id: int) -> Optional[dict]:
    """
    删除单条交易（软删除）：合同行标记 is_deleted=True，台账不再展示，
    同时硬删除该交易已产生的异常及证据（异常属于派生数据，可重新检测生成）。

    报关/收付等原始单据保留，需在数据导入页按 Tab 清空。
    返回 None 表示合同不存在或已删除。
    """
    contract = db.get(Contract, contract_id)
    if contract is None or contract.is_deleted:
        return None

    deleted_anomalies = 0
    if contract.transaction_id:
        anomaly_ids = [
            row[0]
            for row in db.query(Anomaly.id)
            .filter(Anomaly.transaction_id == contract.transaction_id)
            .all()
        ]
        if anomaly_ids:
            db.query(AnomalyEvidence).filter(
                AnomalyEvidence.anomaly_id.in_(anomaly_ids)
            ).delete(synchronize_session=False)
            db.query(Anomaly).filter(Anomaly.id.in_(anomaly_ids)).delete(
                synchronize_session=False
            )
            deleted_anomalies = len(anomaly_ids)

    result = {
        "id": contract.id,
        "contract_no": contract.contract_no,
        "transaction_id": contract.transaction_id,
        "deleted_anomalies": deleted_anomalies,
        "mode": "soft_delete",
    }
    contract.is_deleted = True
    db.add(AuditLog(
        actor="system", action="transaction_delete",
        target=f"contract:{contract.contract_no}",
        detail=json.dumps(result, ensure_ascii=False),
    ))
    db.commit()
    return result
