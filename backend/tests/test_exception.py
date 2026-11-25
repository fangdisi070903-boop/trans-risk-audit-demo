#!/usr/bin/env python3
"""
backend/tests/test_exception.py
===============================
异常查询模块测试用例（不依赖 pytest，直接跑：python tests/test_exception.py）。

覆盖：
  E1  列表无筛选：分页结构 / 状态中文映射 / 证据计数 / 排序
  E2  列表筛选：任务ID / 规则编号 / 风险等级 / 处置状态（中文+英文）/ 时间范围 / 分页
  E3  详情：规则信息 + 证据字段对比 + 六流关联单据 + 处置记录 + 建议动作
  E4  状态更新：中文枚举入库 / 处置人 / 备注 / resolved_at / 处置记录 / 幂等 / 非法状态
  E5  路由层统一响应：code / message / msg / data，错误码 4001 / 4003
用法：
  cd backend && python tests/test_exception.py
"""
import json
import os
import sys
import tempfile
from datetime import date, datetime

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

_DB_FILE = os.path.join(tempfile.gettempdir(), "exception_test.db")
if os.path.exists(_DB_FILE):
    os.remove(_DB_FILE)
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_FILE}"

from fastapi.responses import JSONResponse                        # noqa: E402

from app.database import Base, SessionLocal, engine                # noqa: E402
from app.models.anomaly import Anomaly                             # noqa: E402
from app.models.anomaly_evidence import AnomalyEvidence            # noqa: E402
from app.models.approval import ApprovalRecord                     # noqa: E402
from app.models.audit_log import AuditLog                          # noqa: E402
from app.models.contract import Contract                           # noqa: E402
from app.models.declaration import Declaration                     # noqa: E402
from app.models.detection_batch import DetectionBatch              # noqa: E402
from app.models.invoice import Invoice                             # noqa: E402
from app.models.logistics import Logistics                         # noqa: E402
from app.models.payment import Payment                             # noqa: E402
from app.models.rule_def import RuleDef                            # noqa: E402
from app.routers import exception_router                           # noqa: E402
from app.schemas.exception_schema import ExceptionStatusPatchRequest  # noqa: E402
from app.seed_rules import seed_rule_def                           # noqa: E402
from app.services.exception_service import (                       # noqa: E402
    ExceptionNotFoundError,
    ExceptionValidationError,
    get_exception,
    list_exceptions,
    normalize_status,
    update_exception_status,
)


def build_schema():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


# ============================================================
# 测试数据：4 条异常（2 个批次 / 3 个规则 / 3 种状态 / 4 个创建日）
# ============================================================
def seed_data():
    with SessionLocal() as db:
        seed_rule_def(db, force_reset=True)

        b1 = DetectionBatch(triggered_by="manual", started_at=datetime(2025, 6, 1, 9, 0),
                            finished_at=datetime(2025, 6, 1, 9, 1), hit_count=2, status="success")
        b2 = DetectionBatch(triggered_by="manual", started_at=datetime(2025, 7, 1, 9, 0),
                            finished_at=datetime(2025, 7, 1, 9, 1), hit_count=2, status="success")
        db.add_all([b1, b2])
        db.flush()

        # ---- TX-E1 的六流单据（用于详情关联）----
        contract = Contract(contract_no="HT-E1", transaction_id="TX-E1", contract_date=date(2025, 5, 1),
                            customer_name="客户E", supplier_name="供应商E",
                            amount=100000, currency="USD", approval_status="approved")
        db.add(contract)
        db.add(Declaration(declaration_no="BG-E1", transaction_id="TX-E1", contract_no="HT-E1",
                           customs_date=date(2025, 5, 5), customs_currency="USD",
                           declaration_amount=100000, direction="export"))
        db.add(Logistics(transaction_id="TX-E1", shipment_no="WL-E1",
                         origin_port="上海港", dest_port="上海港",
                         ship_date=date(2025, 5, 6), arrival_date=date(2025, 5, 7),
                         transport_mode="sea"))
        db.add(Payment(payment_no="PAY-E1", transaction_id="TX-E1", contract_no="HT-E1",
                       payment_date=date(2025, 5, 10), direction="receive",
                       payer_name="客户E", payee_name="我司", amount=100000, currency="USD"))
        db.add(Invoice(invoice_no="INV-E1", transaction_id="TX-E1", issue_date=date(2025, 5, 11),
                       issuer_name="我司", receiver_name="客户E",
                       amount=100000, tax_amount=0, total_amount=100000))
        db.add(ApprovalRecord(transaction_id="TX-E1", contract_no="HT-E1",
                              approval_type="合同审批", approver="审批人E",
                              approve_date=date(2025, 5, 2), decision="approved"))
        db.flush()

        # ---- 异常 4 条 ----
        a1 = Anomaly(batch_id=b1.id, rule_id=1, transaction_id="TX-E1", risk_level="HIGH",
                     status="pending", summary="合同 HT-E1 已批准但无执行",
                     detail_json={"rule_code": "CONTRACT_NO_EXEC", "rule_name": "有合同无执行",
                                  "suggestion": "核实合同是否已实际执行"},
                     created_at=datetime(2025, 6, 1, 10, 0))
        a2 = Anomaly(batch_id=b1.id, rule_id=8, transaction_id="TX-E1", risk_level="MEDIUM",
                     status="pending", summary="交易 TX-E1 毛利率 0.05%",
                     detail_json={"rule_code": "LOW_GROSS_MARGIN", "rule_name": "低毛利/负毛利",
                                  "suggestion": "核实低毛利原因",
                                  "evidence": [{"source_table": "payment", "source_id": 0,
                                                "source_no": None, "field_name": "gross_margin_pct",
                                                "field_value": "0.05", "is_abnormal": True,
                                                "description": "毛利率低于阈值 0.6%"}]},
                     created_at=datetime(2025, 6, 2, 10, 0))
        a3 = Anomaly(batch_id=b2.id, rule_id=2, transaction_id="TX-E2", risk_level="HIGH",
                     status="verified", assignee="李四", resolved_at=datetime(2025, 7, 2, 9, 0),
                     remark="已确认倒签", summary="合同倒签",
                     detail_json={"rule_code": "CONTRACT_AFTER_DECL", "rule_name": "合同晚于报关"},
                     created_at=datetime(2025, 7, 1, 10, 0))
        a4 = Anomaly(batch_id=b2.id, rule_id=3, transaction_id="TX-E3", risk_level="LOW",
                     status="false_positive", summary="误报",
                     detail_json={"rule_code": "DECL_NO_PAYMENT", "rule_name": "有报关无付款"},
                     created_at=datetime(2025, 8, 1, 10, 0))
        db.add_all([a1, a2, a3, a4])
        db.flush()

        db.add_all([
            AnomalyEvidence(anomaly_id=a1.id, source_table="contract", source_id=contract.id,
                            source_no="HT-E1", field_name="approval_status", field_value="approved",
                            is_abnormal=True, description="合同标记为已批准"),
            AnomalyEvidence(anomaly_id=a1.id, source_table="payment", source_id=0,
                            source_no=None, field_name="id", field_value="NULL",
                            is_abnormal=True, description="无关联收付款记录（期望：存在收付款）"),
            AnomalyEvidence(anomaly_id=a3.id, source_table="declaration", source_id=0,
                            source_no="BG-E2", field_name="customs_date", field_value="2025-06-01",
                            is_abnormal=True, description="报关日期早于合同日期"),
        ])
        db.commit()
        return {"a1": a1.id, "a2": a2.id, "a3": a3.id, "a4": a4.id,
                "b1": b1.id, "b2": b2.id}


def main():
    build_schema()
    ids = seed_data()
    a1, a2, a3, a4 = ids["a1"], ids["a2"], ids["a3"], ids["a4"]
    b1, b2 = ids["b1"], ids["b2"]

    # ---------------- E1 列表无筛选 ----------------
    with SessionLocal() as db:
        data = list_exceptions(db)
    assert data.total == 4 and len(data.items) == 4
    assert data.page == 1 and data.page_size == 20
    # created_at 倒序
    assert [i.id for i in data.items] == [a4, a3, a2, a1], [i.id for i in data.items]
    by_id = {i.id: i for i in data.items}
    assert by_id[a1].status_label == "待核查"
    assert by_id[a3].status_label == "确认异常"
    assert by_id[a4].status_label == "误报"
    assert by_id[a1].evidence_count == 2 and by_id[a3].evidence_count == 1
    assert by_id[a1].rule_code == "CONTRACT_NO_EXEC" and by_id[a1].category_label == "单证勾稽"
    assert by_id[a2].evidence_count == 0
    print("✅ E1 列表：4 条 / created_at 倒序 / 状态中文映射 / 证据计数正确")

    # ---------------- E2 列表筛选 ----------------
    with SessionLocal() as db:
        assert list_exceptions(db, batch_id=b1).total == 2
        assert list_exceptions(db, batch_id=b2).total == 2
        assert list_exceptions(db, rule_id=8).total == 1
        assert list_exceptions(db, risk_level="HIGH").total == 2
        assert list_exceptions(db, risk_level="high").total == 2
        assert list_exceptions(db, status="待核查").total == 2
        assert list_exceptions(db, status="verified").total == 1
        assert list_exceptions(db, status="误报").total == 1

        # 时间范围（按 anomaly.created_at）
        assert list_exceptions(db, date_from=date(2025, 7, 1)).total == 2
        assert list_exceptions(db, date_to=date(2025, 6, 30)).total == 2
        assert list_exceptions(db, date_from=date(2025, 6, 1),
                                date_to=date(2025, 6, 30)).total == 2
        assert list_exceptions(db, date_from=date(2025, 9, 1)).total == 0

        # 分页
        p2 = list_exceptions(db, page=2, page_size=2)
        assert p2.total == 4 and len(p2.items) == 2
        assert [i.id for i in p2.items] == [a2, a1]
        # 组合筛选
        combo = list_exceptions(db, batch_id=b1, risk_level="MEDIUM")
        assert combo.total == 1 and combo.items[0].id == a2

        # 非法筛选
        try:
            list_exceptions(db, risk_level="URGENT")
            assert False, "应抛 ExceptionValidationError"
        except ExceptionValidationError as e:
            assert e.code == 4003
        try:
            list_exceptions(db, status="处理中")
            assert False
        except ExceptionValidationError as e:
            assert e.code == 4003
        try:
            list_exceptions(db, date_from=date(2025, 8, 1), date_to=date(2025, 7, 1))
            assert False
        except ExceptionValidationError as e:
            assert e.code == 4003
    print("✅ E2 筛选：任务/规则/风险/中文状态/时间范围/分页/组合 全部正确，非法值 4003")

    # ---------------- E3 详情 ----------------
    with SessionLocal() as db:
        detail = get_exception(db, a1)
        assert detail.rule.rule_code == "CONTRACT_NO_EXEC"
        assert detail.rule.rule_name == "有合同无执行"
        assert detail.rule.category_label == "单证勾稽"
        assert detail.rule.risk_level == "MEDIUM"   # rule_def 配置值
        assert detail.risk_level == "HIGH"           # 本条命中的实际风险等级
        assert detail.rule.threshold_json == {}
        assert detail.summary and "HT-E1" in detail.summary
        assert detail.suggestion and "核实" in detail.suggestion
        assert detail.status == "pending" and detail.status_label == "待核查"
        assert detail.evidence and len(detail.evidence) == 2
        assert detail.evidence[0].source_table == "contract"
        assert detail.evidence[0].is_abnormal is True
        assert detail.evidence[1].description.startswith("无关联收付款记录")

        related = detail.related_documents
        assert len(related.contracts) == 1 and related.contracts[0]["contract_no"] == "HT-E1"
        assert related.contracts[0]["contract_date"] == "2025-05-01"
        assert len(related.declarations) == 1 and related.declarations[0]["declaration_no"] == "BG-E1"
        assert len(related.logistics) == 1 and related.logistics[0]["origin_port"] == "上海港"
        assert len(related.payments) == 1 and related.payments[0]["amount"] == 100000.0
        assert len(related.invoices) == 1 and related.invoices[0]["invoice_no"] == "INV-E1"
        assert len(related.approvals) == 1 and related.approvals[0]["approver"] == "审批人E"
        assert detail.disposition_records == []

        # 证据兜底：无 anomaly_evidence 行时读 detail_json.evidence
        d2 = get_exception(db, a2)
        assert len(d2.evidence) == 1 and d2.evidence[0].id == 0
        assert d2.evidence[0].field_name == "gross_margin_pct"
        assert d2.rule.category_label == "收益结构"

        try:
            get_exception(db, 999)
            assert False
        except ExceptionNotFoundError:
            pass
    print("✅ E3 详情：规则信息 / 证据对比 / 六流关联单据 / 建议动作 / 处置记录（空）正确")

    # ---------------- E4 状态更新 ----------------
    with SessionLocal() as db:
        res = update_exception_status(db, a1, "确认异常", assignee="张三", remark="核实为异常")
    assert res.status == "verified" and res.status_label == "确认异常"
    assert res.previous_status == "pending" and res.previous_status_label == "待核查"
    assert res.assignee == "张三" and res.remark == "核实为异常"
    assert res.resolved_at is not None and res.changed is True

    with SessionLocal() as db:
        detail = get_exception(db, a1)
        assert detail.status == "verified" and detail.assignee == "张三"
        assert len(detail.disposition_records) == 1
        rec = detail.disposition_records[0]
        assert (rec.from_status, rec.to_status) == ("pending", "verified")
        assert rec.from_status_label == "待核查" and rec.to_status_label == "确认异常"
        assert rec.actor == "张三" and rec.remark == "核实为异常"
        assert db.query(AuditLog).filter(AuditLog.action == "exception_status").count() == 1

    with SessionLocal() as db:
        res2 = update_exception_status(db, a1, "待核查")
    assert res2.status == "pending" and res2.status_label == "待核查"
    assert res2.resolved_at is None
    # 幂等：同状态且无新备注 → changed=False，不重复写处置记录
    with SessionLocal() as db:
        res3 = update_exception_status(db, a1, "待核查")
        assert res3.changed is False
        assert get_exception(db, a1).disposition_records[1].to_status == "pending"
        assert db.query(AuditLog).filter(AuditLog.action == "exception_status").count() == 2

    # 英文代码也接受
    assert normalize_status("closed") == "closed"
    assert normalize_status("已整改") == "closed"
    try:
        normalize_status("处理中")
        assert False
    except ExceptionValidationError as e:
        assert e.code == 4003
    with SessionLocal() as db:
        try:
            update_exception_status(db, 999, "待核查")
            assert False
        except ExceptionNotFoundError:
            pass
    print("✅ E4 状态更新：中文枚举入库 / 处置人备注 / resolved_at / 处置记录 / 幂等 / 非法拦截")

    # ---------------- E5 路由层统一响应 ----------------
    def _call_list(db, **kwargs):
        """直调路由函数时需显式传入所有 Query 默认值。"""
        params = dict(page=1, page_size=20, batch_id=None, rule_id=None,
                      risk_level=None, status=None, date_from=None, date_to=None)
        params.update(kwargs)
        return exception_router.get_exceptions(db=db, **params)

    with SessionLocal() as db:
        r1 = _call_list(db)
        assert r1.code == 0 and r1.message == "ok" and r1.msg == "ok"
        assert r1.data.total == 4

        r2 = exception_router.get_exception_detail(a1, db=db)
        assert r2.code == 0 and r2.data.id == a1

        r3 = exception_router.patch_exception_status(
            a1,
            ExceptionStatusPatchRequest(status="误报", assignee="王五", remark="不构成异常"),
            db=db,
        )
        assert r3.code == 0 and r3.data.status == "false_positive"
        assert r3.data.status_label == "误报" and r3.data.assignee == "王五"

        err = exception_router.get_exception_detail(999, db=db)
        assert isinstance(err, JSONResponse) and err.status_code == 404
        body = json.loads(err.body)
        assert body["code"] == 4001 and body["message"] and body["data"] is None

        err2 = _call_list(db, risk_level="BAD")
        assert isinstance(err2, JSONResponse) and err2.status_code == 400
        assert json.loads(err2.body)["code"] == 4003

        err3 = exception_router.patch_exception_status(
            999, ExceptionStatusPatchRequest(status="已整改"), db=db)
        assert err3.status_code == 404 and json.loads(err3.body)["code"] == 4001

    paths = [route.path for route in exception_router.router.routes]
    assert "/exceptions" in paths
    assert "/exceptions/{exception_id}" in paths
    assert "/exceptions/{exception_id}/status" in paths
    print("✅ E5 路由：3 个端点注册正确，统一响应 code/message/msg/data，错误码 4001/4003")

    print("\n🎉 异常查询模块 5 组测试全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
