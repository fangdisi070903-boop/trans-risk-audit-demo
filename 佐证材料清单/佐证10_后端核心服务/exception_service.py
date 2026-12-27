"""
app/services/exception_service.py
=================================
异常查询业务层：分页筛选 / 详情聚合 / 处置状态更新。

设计要点
  - 列表筛选：batch_id（任务）、rule_id、risk_level、status、created_at 时间范围
  - 详情聚合：规则快照 + 证据链 + 六流关联单据 + 处置记录
  - 处置记录：沿用 audit_log（action='exception_status', target='anomaly:{id}'），
    不新增表 —— anomaly 的处置字段保持内联（§4.2 设计约定）
  - 状态存储码：pending / verified / false_positive / closed
    对外中文：待核查 / 确认异常 / 误报 / 已整改
"""
import json

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, or_, select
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
from app.schemas.exception_schema import (
    STATUS_LABELS,
    DispositionRecord,
    ExceptionDeleteData,
    ExceptionDetailData,
    ExceptionEvidenceItem,
    ExceptionListItem,
    ExceptionListData,
    ExceptionRuleInfo,
    ExceptionStatusData,
    RelatedDocuments,
)
from app.services.rule_service import CATEGORY_LABELS
from app.timeutil import local_day_end_utc, local_day_start_utc

VALID_RISK_LEVELS = {"HIGH", "MEDIUM", "LOW"}
_STATUS_BY_LABEL = {label: code for code, label in STATUS_LABELS.items()}

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


# ---------- 业务异常 ----------
class ExceptionNotFoundError(Exception):
    """异常记录不存在 → code 4001"""


class ExceptionValidationError(Exception):
    """入参非法 → code 4002 / 4003"""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


# ---------- 工具 ----------
def _v(value: Any) -> Any:
    """把 Decimal / date / datetime 转成 JSON 友好值。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def _status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status)


def normalize_status(value: str) -> str:
    """中文标签或英文代码 → 存储码；非法 → 4003。"""
    raw = (value or "").strip()
    if not raw:
        raise ExceptionValidationError(4003, "status 不能为空")
    if raw.lower() in STATUS_LABELS:
        return raw.lower()
    if raw in _STATUS_BY_LABEL:
        return _STATUS_BY_LABEL[raw]
    raise ExceptionValidationError(
        4003,
        f"status 非法：{value}；允许值：{list(STATUS_LABELS.values())} 或 {list(STATUS_LABELS)}",
    )


def _rule_info(db: Session, anomaly: Anomaly) -> ExceptionRuleInfo:
    detail = anomaly.detail_json or {}
    rule = db.query(RuleDef).filter(RuleDef.id == anomaly.rule_id).first()

    if rule is None:
        # 规则被删除时的兜底：用 anomaly 上留存的快照
        return ExceptionRuleInfo(
            rule_id=anomaly.rule_id,
            rule_code=str(detail.get("rule_code") or f"RULE_{anomaly.rule_id}"),
            rule_name=str(detail.get("rule_name") or ""),
            category="",
            category_label="",
            risk_level=anomaly.risk_level,
            threshold_json={},
            enabled=False,
            suggestion=detail.get("suggestion"),
        )

    return ExceptionRuleInfo(
        rule_id=rule.id,
        rule_code=rule.rule_code,
        rule_name=rule.rule_name,
        category=rule.category,
        category_label=CATEGORY_LABELS.get(rule.category, rule.category),
        risk_level=rule.risk_level,
        threshold_json=rule.threshold_json or {},
        enabled=rule.enabled,
        suggestion=rule.suggestion or detail.get("suggestion"),
    )


# ---------- 共用筛选 ----------
def build_anomaly_query(
    db: Session,
    batch_id: Optional[int] = None,
    rule_id: Optional[int] = None,
    risk_level: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
):
    """
    构造异常查询（不含分页），列表与 Excel 导出共用，保证筛选口径一致。
    非法入参抛 ExceptionValidationError(4003)。
    """
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ExceptionValidationError(4003, f"date_from({date_from}) 不能晚于 date_to({date_to})")

    q = db.query(Anomaly)
    # 已软删除合同的异常不再对外展示，保证台账与异常清单口径一致
    q = q.filter(~Anomaly.transaction_id.in_(
        select(Contract.transaction_id).where(
            Contract.is_deleted.is_(True),
            Contract.transaction_id.isnot(None),
        )
    ))

    if batch_id is not None:
        q = q.filter(Anomaly.batch_id == batch_id)

    if rule_id is not None:
        q = q.filter(Anomaly.rule_id == rule_id)

    if risk_level:
        lvl = risk_level.strip().upper()
        if lvl not in VALID_RISK_LEVELS:
            raise ExceptionValidationError(
                4003, f"risk_level 非法：{risk_level}；允许值：{sorted(VALID_RISK_LEVELS)}"
            )
        q = q.filter(Anomaly.risk_level == lvl)

    if status:
        q = q.filter(Anomaly.status == normalize_status(status))

    if date_from is not None:
        q = q.filter(Anomaly.created_at >= local_day_start_utc(date_from))
    if date_to is not None:
        q = q.filter(Anomaly.created_at <= local_day_end_utc(date_to))

    return q


# ---------- 列表 ----------
def list_exceptions(
    db: Session,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    batch_id: Optional[int] = None,
    rule_id: Optional[int] = None,
    risk_level: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> ExceptionListData:
    """分页查询异常结果。"""
    try:
        page = max(1, int(page))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = min(max(1, int(page_size)), MAX_PAGE_SIZE)
    except (TypeError, ValueError):
        page_size = DEFAULT_PAGE_SIZE

    q = build_anomaly_query(
        db,
        batch_id=batch_id,
        rule_id=rule_id,
        risk_level=risk_level,
        status=status,
        date_from=date_from,
        date_to=date_to,
    )
    total = q.count()
    rows = (
        q.order_by(Anomaly.created_at.desc(), Anomaly.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    rule_map = {r.id: r for r in db.query(RuleDef).all()}

    ids = [a.id for a in rows]
    evidence_counts: dict[int, int] = {}
    if ids:
        evidence_counts = dict(
            db.query(AnomalyEvidence.anomaly_id, func.count(AnomalyEvidence.id))
            .filter(AnomalyEvidence.anomaly_id.in_(ids))
            .group_by(AnomalyEvidence.anomaly_id)
            .all()
        )

    items: list[ExceptionListItem] = []
    for a in rows:
        rule = rule_map.get(a.rule_id)
        items.append(ExceptionListItem(
            id=a.id,
            batch_id=a.batch_id,
            transaction_id=a.transaction_id,
            rule_id=a.rule_id,
            rule_code=rule.rule_code if rule else str((a.detail_json or {}).get("rule_code") or ""),
            rule_name=rule.rule_name if rule else str((a.detail_json or {}).get("rule_name") or ""),
            category=rule.category if rule else "",
            category_label=CATEGORY_LABELS.get(rule.category, rule.category) if rule else "",
            risk_level=a.risk_level,
            status=a.status,
            status_label=_status_label(a.status),
            summary=a.summary,
            assignee=a.assignee,
            resolved_at=a.resolved_at,
            remark=a.remark,
            created_at=a.created_at,
            evidence_count=evidence_counts.get(a.id, 0),
        ))

    return ExceptionListData(items=items, total=total, page=page, page_size=page_size)


# ---------- 关联单据 ----------
def _related_documents(db: Session, transaction_id: str) -> RelatedDocuments:
    contracts = db.query(Contract).filter(Contract.transaction_id == transaction_id).all()
    contract_nos = {c.contract_no for c in contracts if c.contract_no}

    declarations = db.query(Declaration).filter(Declaration.transaction_id == transaction_id).all()
    logistics = db.query(Logistics).filter(Logistics.transaction_id == transaction_id).all()
    payments = db.query(Payment).filter(Payment.transaction_id == transaction_id).all()
    invoices = db.query(Invoice).filter(Invoice.transaction_id == transaction_id).all()

    approval_q = db.query(ApprovalRecord).filter(ApprovalRecord.transaction_id == transaction_id)
    if contract_nos:
        approval_q = db.query(ApprovalRecord).filter(or_(
            ApprovalRecord.transaction_id == transaction_id,
            ApprovalRecord.contract_no.in_(contract_nos),
        ))
    approvals = approval_q.all()

    return RelatedDocuments(
        contracts=[{
            "id": c.id, "contract_no": c.contract_no, "contract_date": _v(c.contract_date),
            "customer_name": c.customer_name, "supplier_name": c.supplier_name,
            "amount": _v(c.amount), "currency": c.currency, "approval_status": c.approval_status,
        } for c in contracts],
        declarations=[{
            "id": d.id, "declaration_no": d.declaration_no, "contract_no": d.contract_no,
            "customs_date": _v(d.customs_date), "customs_currency": d.customs_currency,
            "declaration_amount": _v(d.declaration_amount), "direction": d.direction,
        } for d in declarations],
        logistics=[{
            "id": l.id, "shipment_no": l.shipment_no, "origin_port": l.origin_port,
            "dest_port": l.dest_port, "ship_date": _v(l.ship_date),
            "arrival_date": _v(l.arrival_date), "transport_mode": l.transport_mode,
        } for l in logistics],
        payments=[{
            "id": p.id, "payment_no": p.payment_no, "payment_date": _v(p.payment_date),
            "direction": p.direction, "payer_name": p.payer_name, "payee_name": p.payee_name,
            "amount": _v(p.amount), "currency": p.currency, "payment_method": p.payment_method,
        } for p in payments],
        invoices=[{
            "id": i.id, "invoice_no": i.invoice_no, "issue_date": _v(i.issue_date),
            "issuer_name": i.issuer_name, "receiver_name": i.receiver_name,
            "amount": _v(i.amount), "tax_amount": _v(i.tax_amount), "total_amount": _v(i.total_amount),
        } for i in invoices],
        approvals=[{
            "id": r.id, "approval_type": r.approval_type, "approver": r.approver,
            "approve_date": _v(r.approve_date), "decision": r.decision, "remark": r.remark,
        } for r in approvals],
    )


# ---------- 处置记录 ----------
def _disposition_records(db: Session, anomaly_id: int) -> list[DispositionRecord]:
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.action == "exception_status", AuditLog.target == f"anomaly:{anomaly_id}")
        .order_by(AuditLog.id.asc())
        .all()
    )

    records: list[DispositionRecord] = []
    for log in logs:
        try:
            detail = json.loads(log.detail or "{}")
        except (TypeError, ValueError):
            detail = {}

        from_status = str(detail.get("from_status") or "")
        to_status = str(detail.get("to_status") or "")
        records.append(DispositionRecord(
            log_id=log.id,
            actor=log.actor,
            from_status=from_status,
            from_status_label=_status_label(from_status),
            to_status=to_status,
            to_status_label=_status_label(to_status),
            assignee=detail.get("assignee"),
            remark=detail.get("remark"),
            created_at=log.created_at,
        ))
    return records


# ---------- 详情 ----------
def get_exception(db: Session, exception_id: int) -> ExceptionDetailData:
    """异常详情：规则 + 描述 + 证据 + 关联单据 + 建议动作 + 处置状态与记录。"""
    anomaly = db.query(Anomaly).filter(Anomaly.id == exception_id).first()
    if anomaly is None:
        raise ExceptionNotFoundError(f"异常记录不存在：id={exception_id}")

    rule = _rule_info(db, anomaly)

    evidence_rows = (
        db.query(AnomalyEvidence)
        .filter(AnomalyEvidence.anomaly_id == anomaly.id)
        .order_by(AnomalyEvidence.id.asc())
        .all()
    )
    if evidence_rows:
        evidence = [
            ExceptionEvidenceItem(
                id=e.id,
                source_table=e.source_table,
                source_id=e.source_id,
                source_no=e.source_no,
                field_name=e.field_name,
                field_value=e.field_value,
                is_abnormal=e.is_abnormal,
                description=e.description,
            ) for e in evidence_rows
        ]
    else:
        # 兜底：detail_json.evidence（规则函数原始结构）
        evidence = [
            ExceptionEvidenceItem(
                id=0,
                source_table=str(item.get("source_table") or ""),
                source_id=int(item.get("source_id") or 0),
                source_no=item.get("source_no"),
                field_name=item.get("field_name"),
                field_value=item.get("field_value"),
                is_abnormal=bool(item.get("is_abnormal")),
                description=item.get("description"),
            )
            for item in ((anomaly.detail_json or {}).get("evidence") or [])
            if isinstance(item, dict)
        ]

    return ExceptionDetailData(
        id=anomaly.id,
        batch_id=anomaly.batch_id,
        transaction_id=anomaly.transaction_id,
        rule=rule,
        rule_id=anomaly.rule_id,
        rule_code=rule.rule_code,
        rule_name=rule.rule_name,
        category=rule.category,
        category_label=rule.category_label,
        risk_level=anomaly.risk_level,
        summary=anomaly.summary,
        suggestion=rule.suggestion,
        status=anomaly.status,
        status_label=_status_label(anomaly.status),
        assignee=anomaly.assignee,
        resolved_at=anomaly.resolved_at,
        remark=anomaly.remark,
        created_at=anomaly.created_at,
        evidence=evidence,
        related_documents=_related_documents(db, anomaly.transaction_id),
        disposition_records=_disposition_records(db, anomaly.id),
    )


# ---------- 处置状态更新 ----------
def update_exception_status(
    db: Session,
    exception_id: int,
    status: str,
    assignee: Optional[str] = None,
    remark: Optional[str] = None,
) -> ExceptionStatusData:
    """更新处置状态，写入处置人 / 备注，并落一条 audit_log 作为处置记录。"""
    anomaly = db.query(Anomaly).filter(Anomaly.id == exception_id).first()
    if anomaly is None:
        raise ExceptionNotFoundError(f"异常记录不存在：id={exception_id}")

    new_status = normalize_status(status)
    if assignee is not None and len(assignee) > 64:
        raise ExceptionValidationError(4003, "assignee 超长（最多 64 字符）")
    if remark is not None and len(remark) > 2000:
        raise ExceptionValidationError(4003, "remark 超长（最多 2000 字符）")

    previous_status = anomaly.status
    status_changed = new_status != previous_status
    assignee_changed = assignee is not None and assignee != anomaly.assignee
    remark_changed = remark is not None and remark != anomaly.remark

    if not (status_changed or assignee_changed or remark_changed):
        return ExceptionStatusData(
            id=anomaly.id,
            transaction_id=anomaly.transaction_id,
            previous_status=previous_status,
            previous_status_label=_status_label(previous_status),
            status=anomaly.status,
            status_label=_status_label(anomaly.status),
            assignee=anomaly.assignee,
            remark=anomaly.remark,
            resolved_at=anomaly.resolved_at,
            changed=False,
        )

    if assignee is not None:
        anomaly.assignee = assignee
    if remark is not None:
        anomaly.remark = remark

    if status_changed:
        anomaly.status = new_status
        if new_status == "pending":
            anomaly.resolved_at = None
        elif anomaly.resolved_at is None:
            anomaly.resolved_at = datetime.utcnow()

    db.add(AuditLog(
        actor=anomaly.assignee or "system",
        action="exception_status",
        target=f"anomaly:{anomaly.id}",
        detail=json.dumps(
            {
                "anomaly_id": anomaly.id,
                "transaction_id": anomaly.transaction_id,
                "from_status": previous_status,
                "to_status": anomaly.status,
                "status_label": _status_label(anomaly.status),
                "assignee": anomaly.assignee,
                "remark": anomaly.remark,
                "changed_fields": [
                    k for k, changed in (
                        ("status", status_changed),
                        ("assignee", assignee_changed),
                        ("remark", remark_changed),
                    ) if changed
                ],
            },
            ensure_ascii=False,
        ),
    ))
    db.commit()
    db.refresh(anomaly)

    return ExceptionStatusData(
        id=anomaly.id,
        transaction_id=anomaly.transaction_id,
        previous_status=previous_status,
        previous_status_label=_status_label(previous_status),
        status=anomaly.status,
        status_label=_status_label(anomaly.status),
        assignee=anomaly.assignee,
        remark=anomaly.remark,
        resolved_at=anomaly.resolved_at,
        changed=True,
    )


# ---------- 删除异常 ----------
def delete_exception(db: Session, exception_id: int) -> ExceptionDeleteData:
    """彻底删除一条异常及其证据链，并写入审计日志。"""
    anomaly = db.query(Anomaly).filter(Anomaly.id == exception_id).first()
    if anomaly is None:
        raise ExceptionNotFoundError(f"异常记录不存在：id={exception_id}")

    snapshot = {
        "anomaly_id": anomaly.id,
        "batch_id": anomaly.batch_id,
        "transaction_id": anomaly.transaction_id,
        "rule_id": anomaly.rule_id,
        "risk_level": anomaly.risk_level,
        "status": anomaly.status,
        "summary": anomaly.summary,
    }

    deleted_evidence = (
        db.query(AnomalyEvidence)
        .filter(AnomalyEvidence.anomaly_id == anomaly.id)
        .delete(synchronize_session=False)
    )
    db.delete(anomaly)
    db.add(AuditLog(
        actor=anomaly.assignee or "system",
        action="exception_delete",
        target=f"anomaly:{exception_id}",
        detail=json.dumps(
            {**snapshot, "deleted_evidence": deleted_evidence},
            ensure_ascii=False,
        ),
    ))
    db.commit()

    return ExceptionDeleteData(
        id=snapshot["anomaly_id"],
        transaction_id=snapshot["transaction_id"],
        deleted_evidence=deleted_evidence,
    )
