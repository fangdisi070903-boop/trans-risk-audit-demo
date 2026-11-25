#!/usr/bin/env python3
"""
backend/tests/test_detection.py
===============================
检测执行模块测试用例（不依赖 pytest，直接跑：python tests/test_detection.py）。

覆盖：
  T1  12 条规则各自命中（构造最小数据集）
  T2  全量执行：任务状态 / 命中落库 / 审计留痕
  T3  规则编号过滤（只跑 1 条）
  T4  rule_def 风险等级 / 阈值覆盖生效（PATCH 后的风险等级参与检测结果）
  T5  异常入参：date_from > date_to、规则不存在、规则已禁用、空 rule_ids
  T6  detection_batch 状态 success、anomaly/anomaly_evidence 关联、audit_log 留痕
  T7  12 条规则全部已实现：请求 7~12 不再进入跳过清单
用法：
  cd backend && python tests/test_detection.py
"""
import os
import sys
import tempfile
from datetime import date

# 允许从 backend/ 或仓库根目录执行
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

_DB_FILE = os.path.join(tempfile.gettempdir(), "detect_test.db")
if os.path.exists(_DB_FILE):
    os.remove(_DB_FILE)
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_FILE}"

from app.database import Base, SessionLocal, engine          # noqa: E402
from app.models.anomaly import Anomaly                        # noqa: E402
from app.models.anomaly_evidence import AnomalyEvidence       # noqa: E402
from app.models.approval import ApprovalRecord                # noqa: E402
from app.models.audit_log import AuditLog                     # noqa: E402
from app.models.contract import Contract                      # noqa: E402
from app.models.declaration import Declaration                # noqa: E402
from app.models.detection_batch import DetectionBatch         # noqa: E402
from app.models.invoice import Invoice                        # noqa: E402
from app.models.logistics import Logistics                    # noqa: E402
from app.models.payment import Payment                        # noqa: E402
from app.models.rule_def import RuleDef                       # noqa: E402
from app.rules import IMPLEMENTED_RULE_IDS, RULE_FUNCTIONS     # noqa: E402
from app.rules.context import DetectionContext                 # noqa: E402
from app.seed_rules import seed_rule_def                       # noqa: E402
from app.services.detection_service import (                   # noqa: E402
    DetectionFailedError,
    run_detection,
)
from app.services.rule_service import RuleNotFoundError, RuleValidationError  # noqa: E402


D1 = date(2025, 1, 1)
D2 = date(2025, 12, 31)


def build_schema():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


# ============================================================
# 测试数据：一份数据覆盖 6 条规则
# ============================================================
def seed_data():
    with SessionLocal() as db:
        seed_rule_def(db, force_reset=True)

        # ---- R1 有合同无执行：合同 HT-R1 无任何报关/付款/发票 ----
        db.add(Contract(contract_no="HT-R1", transaction_id="TX-R1", contract_date=date(2025, 3, 1),
                        customer_name="客户甲", supplier_name="供应商甲",
                        amount=100000, currency="USD", approval_status="approved"))

        # ---- R2 合同晚于报关：合同 2025-05-10 > 报关 2025-05-01 ----
        db.add(Contract(contract_no="HT-R2", transaction_id="TX-R2", contract_date=date(2025, 5, 10),
                        customer_name="客户乙", supplier_name="供应商乙",
                        amount=200000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R2", transaction_id="TX-R2", contract_no="HT-R2",
                           customs_date=date(2025, 5, 1), customs_currency="USD",
                           declaration_amount=200000, direction="export"))

        # ---- R3 有报关无付款：出口报关，但只有付款(pay)没有收款(receive) ----
        db.add(Contract(contract_no="HT-R3", transaction_id="TX-R3", contract_date=date(2025, 2, 1),
                        customer_name="客户丙", supplier_name="供应商丙",
                        amount=50000, currency="CNY", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R3", transaction_id="TX-R3", contract_no="HT-R3",
                           customs_date=date(2025, 2, 10), customs_currency="CNY",
                           declaration_amount=50000, direction="export"))
        db.add(Payment(payment_no="PAY-R3", transaction_id="TX-R3", contract_no="HT-R3",
                       payment_date=date(2025, 2, 20), direction="pay",
                       payer_name="客户丙", payee_name="供应商丙",
                       amount=50000, currency="CNY"))

        # ---- R4 第三方代付：合同客户=客户丁，实际收款方=第三方丁 ----
        db.add(Contract(contract_no="HT-R4", transaction_id="TX-R4", contract_date=date(2025, 2, 1),
                        customer_name="客户丁", supplier_name="供应商丁",
                        amount=80000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R4", transaction_id="TX-R4", contract_no="HT-R4",
                           customs_date=date(2025, 2, 15), customs_currency="USD",
                           declaration_amount=80000, direction="export"))
        db.add(Payment(payment_no="PAY-R4", transaction_id="TX-R4", contract_no="HT-R4",
                       payment_date=date(2025, 2, 25), direction="receive",
                       payer_name="第三方丁", payee_name="我司",
                       amount=80000, currency="USD"))
        db.add(Invoice(invoice_no="INV-R4", transaction_id="TX-R4", issue_date=date(2025, 2, 26),
                       issuer_name="我司", receiver_name="客户丁",
                       amount=80000, tax_amount=0, total_amount=80000))

        # ---- R5 币种不一致：报关 USD，收款 CNY ----
        db.add(Contract(contract_no="HT-R5", transaction_id="TX-R5", contract_date=date(2025, 4, 1),
                        customer_name="客户戊", supplier_name="供应商戊",
                        amount=30000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R5", transaction_id="TX-R5", contract_no="HT-R5",
                           customs_date=date(2025, 4, 10), customs_currency="USD",
                           declaration_amount=30000, direction="export"))
        db.add(Payment(payment_no="PAY-R5", transaction_id="TX-R5", contract_no="HT-R5",
                       payment_date=date(2025, 4, 20), direction="receive",
                       payer_name="客户戊", payee_name="我司",
                       amount=30000, currency="CNY"))
        db.add(Invoice(invoice_no="INV-R5", transaction_id="TX-R5", issue_date=date(2025, 4, 21),
                       issuer_name="我司", receiver_name="客户戊",
                       amount=30000, tax_amount=0, total_amount=30000))

        # ---- R6 实收超发票：收款 120000，发票 100000 ----
        db.add(Contract(contract_no="HT-R6", transaction_id="TX-R6", contract_date=date(2025, 6, 1),
                        customer_name="客户己", supplier_name="供应商己",
                        amount=100000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R6", transaction_id="TX-R6", contract_no="HT-R6",
                           customs_date=date(2025, 6, 5), customs_currency="USD",
                           declaration_amount=100000, direction="export"))
        db.add(Payment(payment_no="PAY-R6", transaction_id="TX-R6", contract_no="HT-R6",
                       payment_date=date(2025, 6, 10), direction="receive",
                       payer_name="客户己", payee_name="我司",
                       amount=120000, currency="USD"))
        db.add(Invoice(invoice_no="INV-R6", transaction_id="TX-R6", issue_date=date(2025, 6, 11),
                       issuer_name="我司", receiver_name="客户己",
                       amount=100000, tax_amount=0, total_amount=100000))

        # ---- R7 自循环（口径A）：客户 = 供应商 ----
        db.add(Contract(contract_no="HT-R7", transaction_id="TX-R7", contract_date=date(2025, 3, 1),
                        customer_name="循环主体", supplier_name="循环主体",
                        amount=50000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R7", transaction_id="TX-R7", contract_no="HT-R7",
                           customs_date=date(2025, 3, 5), customs_currency="USD",
                           declaration_amount=50000, direction="export"))
        db.add(Payment(payment_no="PAY-R7", transaction_id="TX-R7", contract_no="HT-R7",
                       payment_date=date(2025, 3, 20), direction="receive",
                       payer_name="循环主体", payee_name="我司",
                       amount=50000, currency="USD"))
        db.add(Invoice(invoice_no="INV-R7", transaction_id="TX-R7", issue_date=date(2025, 3, 21),
                       issuer_name="我司", receiver_name="循环主体",
                       amount=50000, tax_amount=0, total_amount=50000))

        # ---- R7 自循环（口径B）：双向闭环资金 主体X→主体Y 与 主体Y→主体X ----
        db.add(Payment(payment_no="PAY-R7B1", transaction_id="TX-R7B",
                       payment_date=date(2025, 11, 1), direction="pay",
                       payer_name="主体X", payee_name="主体Y",
                       amount=1000, currency="USD"))
        db.add(Payment(payment_no="PAY-R7B2", transaction_id="TX-R7B",
                       payment_date=date(2025, 11, 20), direction="receive",
                       payer_name="主体Y", payee_name="主体X",
                       amount=1010, currency="USD"))

        # ---- R8 低毛利：付 99950 / 收 100000 → 毛利率 0.05%；间隔 9 天不触发 R9 ----
        db.add(Contract(contract_no="HT-R8", transaction_id="TX-R8", contract_date=date(2025, 7, 20),
                        customer_name="客户辛", supplier_name="供应商辛",
                        amount=100000, currency="USD", approval_status="approved"))
        db.add(Payment(payment_no="PAY-R8P", transaction_id="TX-R8", contract_no="HT-R8",
                       payment_date=date(2025, 8, 1), direction="pay",
                       payer_name="我司", payee_name="供应商辛",
                       amount=99950, currency="USD"))
        db.add(Payment(payment_no="PAY-R8R", transaction_id="TX-R8", contract_no="HT-R8",
                       payment_date=date(2025, 8, 10), direction="receive",
                       payer_name="客户辛", payee_name="我司",
                       amount=100000, currency="USD"))

        # ---- R9A 快进快出：收付间隔 2 天；毛利率 1% 不触发 R8 ----
        db.add(Contract(contract_no="HT-R9A", transaction_id="TX-R9A", contract_date=date(2025, 8, 25),
                        customer_name="客户壬", supplier_name="供应商壬",
                        amount=10000, currency="USD", approval_status="approved"))
        db.add(Payment(payment_no="PAY-R9A1", transaction_id="TX-R9A", contract_no="HT-R9A",
                       payment_date=date(2025, 9, 1), direction="pay",
                       payer_name="我司", payee_name="供应商壬",
                       amount=9900, currency="USD"))
        db.add(Payment(payment_no="PAY-R9A2", transaction_id="TX-R9A", contract_no="HT-R9A",
                       payment_date=date(2025, 9, 3), direction="receive",
                       payer_name="客户壬", payee_name="我司",
                       amount=10000, currency="USD"))

        # ---- R9B 长期占用：收付间隔 212 天；毛利率 0.99% 不触发 R8 ----
        db.add(Contract(contract_no="HT-R9B", transaction_id="TX-R9B", contract_date=date(2025, 1, 3),
                        customer_name="客户癸", supplier_name="供应商癸",
                        amount=10000, currency="USD", approval_status="approved"))
        db.add(Payment(payment_no="PAY-R9B1", transaction_id="TX-R9B", contract_no="HT-R9B",
                       payment_date=date(2025, 1, 5), direction="pay",
                       payer_name="我司", payee_name="供应商癸",
                       amount=10000, currency="USD"))
        db.add(Payment(payment_no="PAY-R9B2", transaction_id="TX-R9B", contract_no="HT-R9B",
                       payment_date=date(2025, 8, 5), direction="receive",
                       payer_name="客户癸", payee_name="我司",
                       amount=10100, currency="USD"))

        # ---- R10 客户集中度：巨头客户 2000000，前五大占比 90.58% > 60% ----
        db.add(Contract(contract_no="HT-BIG", transaction_id="TX-BIG", contract_date=date(2025, 9, 1),
                        customer_name="巨头客户", supplier_name="供应商巨头",
                        amount=2000000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-BIG", transaction_id="TX-BIG", contract_no="HT-BIG",
                           customs_date=date(2025, 9, 5), customs_currency="USD",
                           declaration_amount=2000000, direction="export"))
        db.add(Payment(payment_no="PAY-BIG", transaction_id="TX-BIG", contract_no="HT-BIG",
                       payment_date=date(2025, 9, 20), direction="receive",
                       payer_name="巨头客户", payee_name="我司",
                       amount=2000000, currency="USD"))
        db.add(Invoice(invoice_no="INV-BIG", transaction_id="TX-BIG", issue_date=date(2025, 9, 21),
                       issuer_name="我司", receiver_name="巨头客户",
                       amount=2000000, tax_amount=0, total_amount=2000000))

        # ---- R11 转口无位移：起运港 = 目的港 ----
        db.add(Logistics(transaction_id="TX-R11", shipment_no="WL-R11",
                         origin_port="上海港", dest_port="上海港",
                         ship_date=date(2025, 10, 1), arrival_date=date(2025, 10, 2),
                         transport_mode="sea"))
        # 负向样本：正常位移（不命中 R11）
        db.add(Logistics(transaction_id="TX-OK", shipment_no="WL-OK",
                         origin_port="上海港", dest_port="洛杉矶港",
                         ship_date=date(2025, 7, 6), arrival_date=date(2025, 7, 20),
                         transport_mode="sea"))

        # ---- R12 无审批记录 ----
        db.add(Contract(contract_no="HT-R12", transaction_id="TX-R12", contract_date=date(2025, 10, 1),
                        customer_name="客户子", supplier_name="供应商子",
                        amount=10000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R12", transaction_id="TX-R12", contract_no="HT-R12",
                           customs_date=date(2025, 10, 5), customs_currency="USD",
                           declaration_amount=10000, direction="export"))
        db.add(Payment(payment_no="PAY-R12", transaction_id="TX-R12", contract_no="HT-R12",
                       payment_date=date(2025, 10, 20), direction="receive",
                       payer_name="客户子", payee_name="我司",
                       amount=10000, currency="USD"))
        db.add(Invoice(invoice_no="INV-R12", transaction_id="TX-R12", issue_date=date(2025, 10, 21),
                       issuer_name="我司", receiver_name="客户子",
                       amount=10000, tax_amount=0, total_amount=10000))

        # ---- R12N 有审批记录但审批日期为空 ----
        db.add(Contract(contract_no="HT-R12N", transaction_id="TX-R12N", contract_date=date(2025, 10, 1),
                        customer_name="客户丑", supplier_name="供应商丑",
                        amount=10000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-R12N", transaction_id="TX-R12N", contract_no="HT-R12N",
                           customs_date=date(2025, 10, 5), customs_currency="USD",
                           declaration_amount=10000, direction="export"))
        db.add(Payment(payment_no="PAY-R12N", transaction_id="TX-R12N", contract_no="HT-R12N",
                       payment_date=date(2025, 10, 20), direction="receive",
                       payer_name="客户丑", payee_name="我司",
                       amount=10000, currency="USD"))
        db.add(Invoice(invoice_no="INV-R12N", transaction_id="TX-R12N", issue_date=date(2025, 10, 21),
                       issuer_name="我司", receiver_name="客户丑",
                       amount=10000, tax_amount=0, total_amount=10000))
        db.add(ApprovalRecord(transaction_id="TX-R12N", contract_no="HT-R12N",
                              approval_type="合同审批", approver="审批人B",
                              approve_date=None, decision="approved"))

        # ---- 干净交易（不应命中任何规则）----
        db.add(Contract(contract_no="HT-OK", transaction_id="TX-OK", contract_date=date(2025, 7, 1),
                        customer_name="干净客户", supplier_name="干净供应商",
                        amount=10000, currency="USD", approval_status="approved"))
        db.add(Declaration(declaration_no="BG-OK", transaction_id="TX-OK", contract_no="HT-OK",
                           customs_date=date(2025, 7, 5), customs_currency="USD",
                           declaration_amount=10000, direction="export"))
        db.add(Payment(payment_no="PAY-OK", transaction_id="TX-OK", contract_no="HT-OK",
                       payment_date=date(2025, 7, 10), direction="receive",
                       payer_name="干净客户", payee_name="我司",
                       amount=10000, currency="USD"))
        db.add(Invoice(invoice_no="INV-OK", transaction_id="TX-OK", issue_date=date(2025, 7, 11),
                       issuer_name="我司", receiver_name="干净客户",
                       amount=10000, tax_amount=0, total_amount=10000))

        # ---- 表外数据：日期在范围之外，应被过滤掉（R1 不命中它）----
        db.add(Contract(contract_no="HT-OLD", transaction_id="TX-OLD", contract_date=date(2020, 1, 1),
                        customer_name="旧客户", supplier_name="旧供应商",
                        amount=1000, currency="USD", approval_status="approved"))

        # ---- 审批留痕：除 HT-R12（无记录）、HT-R12N（日期为空）外，其余已批准合同都补齐 ----
        for contract_no, txn in [
            ("HT-R1", "TX-R1"), ("HT-R2", "TX-R2"), ("HT-R3", "TX-R3"), ("HT-R4", "TX-R4"),
            ("HT-R5", "TX-R5"), ("HT-R6", "TX-R6"), ("HT-OK", "TX-OK"),
            ("HT-R7", "TX-R7"), ("HT-R8", "TX-R8"), ("HT-R9A", "TX-R9A"),
            ("HT-R9B", "TX-R9B"), ("HT-BIG", "TX-BIG"),
        ]:
            db.add(ApprovalRecord(transaction_id=txn, contract_no=contract_no,
                                  approval_type="合同审批", approver="审批人A",
                                  approve_date=date(2025, 1, 20), decision="approved"))

        db.commit()


def hits_by_rule(db):
    """{rule_id: [anomaly...]}"""
    out = {}
    for a in db.query(Anomaly).all():
        out.setdefault(a.rule_id, []).append(a)
    return out


# ============================================================
# 测试
# ============================================================
def test_rule_functions_directly():
    """T1 规则函数直调（不走引擎）：确认 12 条规则各自命中且字段齐全。"""
    with SessionLocal() as db:
        ctx = DetectionContext(db, date_from=D1, date_to=D2,
                               rule_thresholds={4: {"exclude_counterparty": []}, 6: {"min_diff": 0.01}})
        expect = {
            1: 1, 2: 1, 3: 2, 4: 1, 5: 1, 6: 1,      # 规则3 命中 BG-R2 与 BG-R3
            7: 2, 8: 1, 9: 2, 10: 5, 11: 1, 12: 2,    # 7=口径A+口径B；10=前五大各1条
        }
        assert IMPLEMENTED_RULE_IDS == tuple(range(1, 13)), IMPLEMENTED_RULE_IDS
        for rid in IMPLEMENTED_RULE_IDS:
            hits = RULE_FUNCTIONS[rid](ctx) or []
            assert len(hits) >= 1, f"规则 {rid} 未命中"
            for h in hits:
                for key in ("transaction_id", "summary", "evidence", "risk_level", "suggestion"):
                    assert key in h, f"规则 {rid} 命中项缺字段 {key}"
                assert isinstance(h["evidence"], list) and h["evidence"], f"规则 {rid} 证据为空"
                for e in h["evidence"]:
                    assert e["source_table"] in (
                        "contract", "declaration", "payment", "logistics", "invoice", "approval"
                    ), f"规则 {rid} 证据 source_table 非法：{e['source_table']}"
            assert expect[rid] == len(hits), f"规则 {rid} 命中数 {len(hits)}（期望 {expect[rid]}）"
    print("✅ T1 12 条规则直调全部命中（合计 20 条），命中项 5 字段 + 证据合法")


def test_full_run():
    """T2 全量执行：任务状态 / 命中落库 / 审计留痕。"""
    with SessionLocal() as db:
        res = run_detection(db, D1, D2)

    assert res.status == "success"
    assert res.batch_id > 0
    assert res.total_hits == 20, res.total_hits
    counts = {s.rule_id: s.hit_count for s in res.rule_hit_counts}
    assert counts == {1: 1, 2: 1, 3: 2, 4: 1, 5: 1, 6: 1,
                      7: 2, 8: 1, 9: 2, 10: 5, 11: 1, 12: 2}, counts
    # 合同 14 笔（TX-OLD 日期在范围外被过滤）+ TX-R7B（无合同，仅资金）+ TX-R11（仅物流）
    assert res.transaction_count == 16, res.transaction_count
    assert res.skipped_rules == [], res.skipped_rules

    with SessionLocal() as db:
        batch = db.query(DetectionBatch).filter(DetectionBatch.id == res.batch_id).first()
        assert batch.status == "success"
        assert batch.hit_count == 20 and batch.total_transactions == 16
        assert batch.finished_at is not None

        anomalies = db.query(Anomaly).filter(Anomaly.batch_id == res.batch_id).all()
        assert len(anomalies) == 20
        assert {a.rule_id for a in anomalies} == set(range(1, 13))
        for a in anomalies:
            assert a.transaction_id and a.status == "pending"
            assert a.risk_level in ("HIGH", "MEDIUM", "LOW")

        ev_cnt = db.query(AnomalyEvidence).count()
        assert ev_cnt >= 12 * 3, ev_cnt

        log = db.query(AuditLog).filter(AuditLog.action == "detect").first()
        assert log is not None and log.target == f"batch:{res.batch_id}"

        r2 = [a for a in anomalies if a.rule_id == 2][0]
        assert r2.transaction_id == "TX-R2" and r2.risk_level == "HIGH"
        assert "倒签" in r2.summary

        # 规则 8 毛利率落库：TX-R8 的 0.05%
        r8 = [a for a in anomalies if a.rule_id == 8][0]
        assert r8.transaction_id == "TX-R8" and "0.05" in r8.summary, r8.summary

        # 规则 9 两类口径都命中（落库风险等级以 rule_def 为准，此处校验命中说明）
        r9 = {a.transaction_id: a for a in anomalies if a.rule_id == 9}
        assert set(r9) == {"TX-R9A", "TX-R9B"}, set(r9)
        assert "快进快出" in r9["TX-R9A"].summary
        assert "长期占用" in r9["TX-R9B"].summary
    print(f"✅ T2 全量执行：batch={res.batch_id} status=success 命中 {len(anomalies)} 条 / 证据 {ev_cnt} 条 / 审计留痕 OK")


def test_rule_filter():
    """T3 只跑规则 2。"""
    with SessionLocal() as db:
        res = run_detection(db, D1, D2, rule_ids=[2])
    assert len(res.rule_hit_counts) == 1
    assert res.rule_hit_counts[0].rule_id == 2 and res.total_hits == 1
    assert res.skipped_rules == []
    print("✅ T3 rule_ids=[2] → 仅执行 1 条规则，命中 1 条")

def test_risk_level_override():
    """T4 rule_def 的风险等级覆盖规则函数默认值（模拟 §6.4 PATCH 后的效果）。"""
    with SessionLocal() as db:
        rule = db.query(RuleDef).filter(RuleDef.id == 1).first()
        rule.risk_level = "HIGH"
        db.commit()

    with SessionLocal() as db:
        res = run_detection(db, D1, D2, rule_ids=[1])
        a = db.query(Anomaly).filter(Anomaly.batch_id == res.batch_id).first()
        assert a.risk_level == "HIGH", a.risk_level

    with SessionLocal() as db:  # 复原
        rule = db.query(RuleDef).filter(RuleDef.id == 1).first()
        rule.risk_level = "MEDIUM"
        db.commit()
    print("✅ T4 规则1 默认 MEDIUM → rule_def 改 HIGH 后命中结果为 HIGH（配置生效）")


def test_bad_input():
    """T5 异常入参。"""
    with SessionLocal() as db:
        # date_from > date_to
        try:
            run_detection(db, D2, D1)
            assert False, "应抛 RuleValidationError"
        except RuleValidationError as e:
            assert e.code == 4003

        # 规则不存在
        try:
            run_detection(db, D1, D2, rule_ids=[99])
            assert False
        except RuleNotFoundError:
            pass

        # 空 rule_ids
        try:
            run_detection(db, D1, D2, rule_ids=[])
            assert False
        except RuleValidationError as e:
            assert e.code == 4003

        # 规则已禁用
        rule = db.query(RuleDef).filter(RuleDef.id == 3).first()
        rule.enabled = False
        db.commit()
        try:
            run_detection(db, D1, D2, rule_ids=[3])
            assert False
        except RuleValidationError as e:
            assert e.code == 4003 and "禁用" in str(e)

        rule.enabled = True
        db.commit()
    print("✅ T5 异常入参：日期倒挂 / 规则不存在 / 空列表 / 规则已禁用 全部正确拦截")


def test_all_rules_implemented():
    """T7 12 条规则全部已实现：请求 7~12 不再进入跳过清单。"""
    with SessionLocal() as db:
        res = run_detection(db, D1, D2, rule_ids=[1, 7, 12])
    assert [s.rule_id for s in res.rule_hit_counts] == [1, 7, 12]
    assert res.skipped_rules == []
    counts = {s.rule_id: s.hit_count for s in res.rule_hit_counts}
    assert counts == {1: 1, 7: 2, 12: 2}, counts
    assert res.total_hits == 5, res.total_hits
    print("✅ T7 rule_ids=[1,7,12] → 3 条全部执行（命中 1/2/2），跳过清单为空")


def test_clean_data_no_hits():
    """T2b 负向验证：修正关键数据后，规则 1/2/6/12 归零（避免误杀）。"""
    with SessionLocal() as db:
        # 把付款全部改为收款并统一币种
        for p in db.query(Payment).all():
            if p.direction == "pay":
                p.direction = "receive"
                p.payer_name = "客户丙"
            p.currency = "USD"
        for a in db.query(Anomaly).all():
            db.delete(a)
        db.query(AnomalyEvidence).delete()
        db.commit()

        # 合同日期全部改到报关之前 + 取消 approved 状态
        for c in db.query(Contract).all():
            c.contract_date = date(2025, 1, 1)
            c.approval_status = "inexecuted"  # 规则 1 / 12 均依赖 approved
        # 发票补足（放大到远超任何收款合计），避免 R6
        for inv in db.query(Invoice).all():
            inv.total_amount = 999999999
        db.commit()

        res = run_detection(db, D1, D2)
    counts = {s.rule_id: s.hit_count for s in res.rule_hit_counts}
    assert res.status == "success"
    # 合同日期改到报关日之前 → 规则 2 归零；发票金额放大 → 规则 6 归零
    assert counts[2] == 0, counts
    assert counts[6] == 0, counts
    # 取消 approved → 规则 1（有合同无执行）与规则 12（留痕缺失）归零
    assert counts[1] == 0 and counts[12] == 0, counts
    assert res.total_hits < 20, res.total_hits
    print(f"✅ T2b 修正数据后 total_hits 20→{res.total_hits}，规则1/2/6/12 全部归零（无误杀）")


def main():
    build_schema()
    seed_data()

    test_rule_functions_directly()
    test_full_run()
    test_rule_filter()
    test_risk_level_override()
    test_bad_input()
    test_all_rules_implemented()
    test_clean_data_no_hits()

    print("\n🎉 检测执行模块 7 组测试全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
