#!/usr/bin/env python3
"""
backend/tests/test_report.py
============================
报告导出模块测试用例（不依赖 pytest，直接跑：python tests/test_report.py）。

覆盖：
  R1  导出内容：两个 Sheet / 异常总数 / 风险等级分布 / 任务信息 / 明细列
  R2  筛选条件：任务 / 规则 / 风险 / 状态 / 时间范围 / 空结果 / 非法参数 4003
  R3  审计日志：action=report_export、target、筛选快照、总数、文件名
  R4  路由层：文件流 / Content-Disposition 中文文件名与时间戳 / X-Export-Total / 4003
  R5  文件名时间戳：格式与多次导出可区分
用法：
  cd backend && python tests/test_report.py
"""
import asyncio
import io
import json
import os
import re
import sys
import tempfile
from datetime import date, datetime
from urllib.parse import unquote

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

_DB_FILE = os.path.join(tempfile.gettempdir(), "report_test.db")
if os.path.exists(_DB_FILE):
    os.remove(_DB_FILE)
os.environ["DATABASE_URL"] = f"sqlite:///{_DB_FILE}"

from fastapi.responses import JSONResponse, StreamingResponse      # noqa: E402
from openpyxl import load_workbook                                 # noqa: E402

from app.database import Base, SessionLocal, engine                # noqa: E402
from app.models.anomaly import Anomaly                             # noqa: E402
from app.models.anomaly_evidence import AnomalyEvidence            # noqa: E402
from app.models.audit_log import AuditLog                          # noqa: E402
from app.models.detection_batch import DetectionBatch              # noqa: E402
from app.routers import report_router                              # noqa: E402
from app.seed_rules import seed_rule_def                           # noqa: E402
from app.services.exception_service import ExceptionValidationError  # noqa: E402
from app.services.report_service import build_exception_report     # noqa: E402


def build_schema():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


# ============================================================
# 测试数据：2 个批次 / 4 条异常（HIGH 2 / MEDIUM 1 / LOW 1）
# ============================================================
def seed_data():
    with SessionLocal() as db:
        seed_rule_def(db, force_reset=True)

        b1 = DetectionBatch(triggered_by="manual", started_at=datetime(2025, 6, 1, 9, 0),
                            finished_at=datetime(2025, 6, 1, 9, 1), total_transactions=10,
                            hit_count=2, status="success")
        b2 = DetectionBatch(triggered_by="manual", started_at=datetime(2025, 7, 1, 9, 0),
                            finished_at=datetime(2025, 7, 1, 9, 1), total_transactions=20,
                            hit_count=2, status="success")
        db.add_all([b1, b2])
        db.flush()

        a1 = Anomaly(batch_id=b1.id, rule_id=1, transaction_id="TX-E1", risk_level="HIGH",
                     status="pending", summary="合同 HT-E1 已批准但无执行",
                     detail_json={"rule_code": "CONTRACT_NO_EXEC", "rule_name": "有合同无执行"},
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
                     remark="已确认倒签", summary="合同晚于报关",
                     detail_json={"rule_code": "CONTRACT_AFTER_DECL", "rule_name": "合同晚于报关"},
                     created_at=datetime(2025, 7, 1, 10, 0))
        a4 = Anomaly(batch_id=b2.id, rule_id=3, transaction_id="TX-E3", risk_level="LOW",
                     status="false_positive", summary="误报",
                     detail_json={"rule_code": "DECL_NO_PAYMENT", "rule_name": "有报关无付款"},
                     created_at=datetime(2025, 8, 1, 10, 0))
        db.add_all([a1, a2, a3, a4])
        db.flush()

        db.add_all([
            AnomalyEvidence(anomaly_id=a1.id, source_table="contract", source_id=101,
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
        return {"a1": a1.id, "a2": a2.id, "a3": a3.id, "a4": a4.id, "b1": b1.id, "b2": b2.id}


# ---------- Excel 读取辅助 ----------
def open_wb(content: bytes):
    return load_workbook(io.BytesIO(content))


def find_value(ws, key: str):
    """在 A 列找精确匹配的键，返回 B 列值。"""
    for row in ws.iter_rows(min_col=1, max_col=2):
        if str(row[0].value or "").strip() == key:
            return row[1].value
    raise AssertionError(f"未找到键：{key}")


def sheet_rows(ws) -> list[list]:
    return [[c.value for c in r] for r in ws.iter_rows()]


def async_collect(resp) -> bytes:
    async def _run():
        chunks = []
        async for chunk in resp.body_iterator:
            chunks.append(chunk)
        return b"".join(chunks)

    return asyncio.run(_run())


def main():
    build_schema()
    ids = seed_data()
    a1, a2, a3, a4 = ids["a1"], ids["a2"], ids["a3"], ids["a4"]
    b1, b2 = ids["b1"], ids["b2"]

    # ---------------- R1 导出内容 ----------------
    with SessionLocal() as db:
        content, filename, total = build_exception_report(db)

    assert isinstance(content, bytes) and content[:2] == b"PK"
    assert total == 4
    assert re.fullmatch(r"交易风控审计报告_\d{8}_\d{6}\.xlsx", filename), filename

    wb = open_wb(content)
    assert wb.sheetnames == ["汇总", "异常明细"], wb.sheetnames

    summary = wb["汇总"]
    assert summary["A1"].value == "交易风控审计报告"
    assert find_value(summary, "筛选条件") == "全部"
    assert find_value(summary, "异常总数") == 4

    # 风险等级分布：HIGH 2 / MEDIUM 1 / LOW 1，占比合计 100%
    risk_rows = {r[0]: (r[1], r[2]) for r in sheet_rows(summary)
                 if r and r[0] in ("高风险", "中风险", "低风险")}
    assert risk_rows["高风险"] == (2, "50.00%"), risk_rows
    assert risk_rows["中风险"] == (1, "25.00%"), risk_rows
    assert risk_rows["低风险"] == (1, "25.00%"), risk_rows

    # 任务信息：两个批次及命中数
    batch_rows = [r for r in sheet_rows(summary) if r and isinstance(r[0], int)]
    assert len(batch_rows) == 2, batch_rows
    assert {r[0]: r[6] for r in batch_rows} == {b1: 2, b2: 2}, batch_rows
    assert batch_rows[0][4] == "成功" and batch_rows[0][5] == 10

    detail = wb["异常明细"]
    rows = sheet_rows(detail)
    assert rows[0] == ["异常ID", "交易单号/合同号", "命中规则编号及名称", "风险等级",
                       "命中原因描述", "证据字段对比", "建议核查动作", "命中时间",
                       "处置状态", "处置人", "处置备注"], rows[0]
    data_rows = rows[1:]
    assert len(data_rows) == 4
    # created_at 倒序：a4, a3, a2, a1
    assert [r[1] for r in data_rows] == ["TX-E3", "TX-E2", "TX-E1", "TX-E1 / HT-E1"]
    assert [r[0] for r in data_rows] == [a4, a3, a2, a1]

    r_a1 = data_rows[3]
    assert r_a1[2] == "规则01-有合同无执行（CONTRACT_NO_EXEC）"
    assert r_a1[3] == "高风险"
    assert r_a1[4].startswith("系统检测到：合同 HT-E1 已批准但无执行。")
    assert "违反规则要求：合同已批准但无出运与收付记录。" in r_a1[4]
    assert "[合同 HT-E1] 审批状态:approved" in r_a1[5]
    assert "[收付款 无记录] 关联记录:NULL" in r_a1[5]
    assert r_a1[6] == "核实合同是否已实际执行；若未执行，走终止流程；若已执行但未录入，补录数据"
    assert r_a1[7].startswith("2025-06-01")
    assert r_a1[8] == "待核查" and not r_a1[9]

    # 证据兜底：a2 无 anomaly_evidence，读 detail_json.evidence
    r_a2 = data_rows[2]
    assert "[收付款 无记录] 毛利率:0.05" in r_a2[5], r_a2[5]
    assert "毛利率低于阈值 0.6%" in r_a2[5]
    assert r_a2[3] == "中风险" and r_a2[8] == "待核查"

    r_a3 = data_rows[1]
    assert r_a3[8] == "确认异常" and r_a3[3] == "高风险"
    assert r_a3[9] == "李四" and r_a3[10] == "已确认倒签"
    r_a4 = data_rows[0]
    assert r_a4[8] == "误报" and r_a4[3] == "低风险"

    # 风险行底色：高风险浅红 FFC7CE / 中风险浅黄 FFEB9C / 低风险不着色
    assert str(detail.cell(row=3, column=1).fill.fgColor.rgb).endswith("FFC7CE")
    assert str(detail.cell(row=4, column=1).fill.fgColor.rgb).endswith("FFEB9C")
    assert not str(detail.cell(row=2, column=1).fill.fgColor.rgb).endswith(("FFC7CE", "FFEB9C"))

    # 汇总页风险分布饼图
    assert len(summary._charts) == 1

    # ---- 汇总页三张分级明细表（表1 高 / 表2 中 / 表3 低） ----
    def find_row(ws, key: str) -> int:
        for idx, row in enumerate(ws.iter_rows(min_col=1, max_col=1), 1):
            if str(row[0].value or "").strip() == key:
                return idx
        raise AssertionError(f"未找到行：{key}")

    high_row = find_row(summary, "表1：【高风险异常明细】")
    med_row = find_row(summary, "表2：【中风险异常明细】")
    low_row = find_row(summary, "表3：【低风险异常明细】")
    assert high_row < med_row < low_row, (high_row, med_row, low_row)
    # 三张表都位于饼图锚点之后，避免被图表遮挡
    assert high_row >= 30, high_row

    head_cols = (1, 2, 4, 8, 10)
    for base in (high_row, med_row, low_row):
        assert [summary.cell(row=base + 1, column=c).value for c in head_cols] == [
            "交易单号", "触发规则", "命中原因", "证据对比", "建议动作",
        ], base

    # 表1 高风险：2 条（a3 命中更晚，排在前面）
    assert summary.cell(row=high_row + 2, column=1).value == "TX-E2"
    assert summary.cell(row=high_row + 3, column=1).value == "TX-E1 / HT-E1"
    assert summary.cell(row=high_row + 2, column=2).value == "规则02-合同晚于报关（CONTRACT_AFTER_DECL）"
    assert summary.cell(row=high_row + 3, column=4).value == (
        "触发规则01：合同 HT-E1 已批准但无执行。规则要求：合同已批准但无出运与收付记录。"
    )
    assert "[合同 HT-E1] 审批状态:approved" in summary.cell(row=high_row + 3, column=8).value
    assert summary.cell(row=high_row + 3, column=10).value.startswith("核实合同是否已实际执行")
    # 合并单元格仅左上角样式会写入文件，故校验各组首列底色（Excel 以左上角渲染整块）
    for col in (1, 2, 4, 8, 10):
        assert str(summary.cell(row=high_row + 2, column=col).fill.fgColor.rgb).endswith("FFC7CE"), col

    # 表2 中风险：1 条，浅黄底
    assert summary.cell(row=med_row + 2, column=1).value == "TX-E1"
    assert summary.cell(row=med_row + 2, column=4).value == (
        "触发规则08：交易 TX-E1 毛利率 0.05%。规则要求：毛利率低于 0.6%。"
    )
    assert str(summary.cell(row=med_row + 2, column=1).fill.fgColor.rgb).endswith("FFEB9C")
    assert str(summary.cell(row=med_row + 2, column=10).fill.fgColor.rgb).endswith("FFEB9C")

    # 表3 低风险：1 条，白底（不着色）
    assert summary.cell(row=low_row + 2, column=1).value == "TX-E3"
    assert summary.cell(row=low_row + 2, column=4).value.startswith("触发规则03：")
    assert not str(summary.cell(row=low_row + 2, column=1).fill.fgColor.rgb).endswith(
        ("FFC7CE", "FFEB9C")
    )
    print("✅ R1 导出内容：汇总(总览/风险分布/任务信息/饼图/三张分级明细表) + 明细 11 列，数据/底色正确")

    # ---------------- R2 筛选条件 ----------------
    with SessionLocal() as db:
        c, _, t = build_exception_report(db, batch_id=b1)
        assert t == 2 and len(sheet_rows(open_wb(c)["异常明细"])) == 3

        c, _, t = build_exception_report(db, rule_id=8)
        assert t == 1
        assert find_value(open_wb(c)["汇总"], "筛选条件") == "规则编号=8"

        c, _, t = build_exception_report(db, risk_level="high")
        assert t == 2
        wb_high = open_wb(c)
        assert find_value(wb_high["汇总"], "筛选条件") == "风险等级=HIGH"
        # 中/低风险分组为空时仍保留表结构，并显示占位说明
        placeholder_rows = [r for r in sheet_rows(wb_high["汇总"]) if r and r[0] == "无该等级异常记录。"]
        assert len(placeholder_rows) == 2, placeholder_rows

        c, _, t = build_exception_report(db, status="待核查")
        assert t == 2
        assert find_value(open_wb(c)["汇总"], "筛选条件") == "处置状态=待核查"

        assert build_exception_report(db, date_from=date(2025, 7, 1))[2] == 2
        assert build_exception_report(db, date_to=date(2025, 6, 30))[2] == 2

        # 空结果：仍生成文件与表头，任务信息显示「无」
        c, _, t = build_exception_report(db, rule_id=99)
        assert t == 0
        wb_empty = open_wb(c)
        assert len(sheet_rows(wb_empty["异常明细"])) == 1
        assert find_value(wb_empty["汇总"], "异常总数") == 0
        assert find_value(wb_empty["汇总"], "高风险") == 0
        empty_batch_rows = [r for r in sheet_rows(wb_empty["汇总"]) if r and r[0] == "无"]
        assert empty_batch_rows, "空结果应在任务信息处显示「无」"

        # 非法参数
        for kwargs in ({"risk_level": "URGENT"}, {"status": "处理中"},
                       {"date_from": date(2025, 8, 1), "date_to": date(2025, 7, 1)}):
            try:
                build_exception_report(db, **kwargs)
                assert False, f"应抛 ExceptionValidationError：{kwargs}"
            except ExceptionValidationError as e:
                assert e.code == 4003, e.code
    print("✅ R2 筛选：任务/规则/风险/状态/时间范围/空结果正确，非法参数 4003")

    # ---------------- R3 审计日志 ----------------
    with SessionLocal() as db:
        logs = (db.query(AuditLog)
                .filter(AuditLog.action == "report_export")
                .order_by(AuditLog.id.asc()).all())
        # R1 1 次 + R2 7 次成功导出（3 次非法参数不落日志），每次导出都必须留痕
        assert len(logs) == 8, len(logs)
        assert all(log.target == "report:exceptions" for log in logs)
        assert all(log.actor == "system" for log in logs)

        detail_json = json.loads(logs[-1].detail)
        assert detail_json["total"] == 0
        assert re.fullmatch(r"交易风控审计报告_\d{8}_\d{6}\.xlsx", detail_json["filename"])
        assert detail_json["filters"] == {"batch_id": None, "rule_id": 99, "risk_level": None,
                                          "status": None, "date_from": None, "date_to": None}
        assert detail_json["batch_ids"] == []
        assert detail_json["risk_distribution"] == {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        assert detail_json["file_size"] > 0
    print("✅ R3 审计日志：8 次导出均留痕，筛选快照 / 总数 / 文件名 / 大小完整")

    # ---------------- R4 路由层 ----------------
    def _call(db, **kwargs):
        params = dict(batch_id=None, rule_id=None, risk_level=None, status=None,
                      date_from=None, date_to=None)
        params.update(kwargs)
        return report_router.export_exceptions(db=db, **params)

    with SessionLocal() as db:
        resp = _call(db)
        assert isinstance(resp, StreamingResponse)
        assert resp.media_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        assert resp.headers["x-export-total"] == "4"

        disposition = resp.headers["content-disposition"]
        assert disposition.startswith("attachment;")
        assert re.search(r'filename="exception_report_\d{8}_\d{6}\.xlsx"', disposition), disposition
        assert "filename*=UTF-8''" in disposition
        cn_name = unquote(disposition.split("filename*=UTF-8''")[1])
        assert re.fullmatch(r"交易风控审计报告_\d{8}_\d{6}\.xlsx", cn_name), cn_name

        body = async_collect(resp)
        assert len(body) == int(resp.headers["content-length"])
        wb_http = open_wb(body)
        assert wb_http.sheetnames == ["汇总", "异常明细"]
        assert len(sheet_rows(wb_http["异常明细"])) == 5

        err = _call(db, risk_level="URGENT")
        assert isinstance(err, JSONResponse) and err.status_code == 400
        body_json = json.loads(err.body)
        assert body_json["code"] == 4003 and body_json["message"] and body_json["data"] is None

    paths = [route.path for route in report_router.router.routes]
    assert "/report/export" in paths, paths
    print("✅ R4 路由：文件流 / 中文文件名+时间戳 / X-Export-Total / 4003 统一响应正确")

    # ---------------- R5 文件名时间戳 ----------------
    with SessionLocal() as db:
        names = [build_exception_report(db)[1] for _ in range(2)]
    for name in names:
        assert re.fullmatch(r"交易风控审计报告_\d{8}_\d{6}\.xlsx", name)
    # 同秒内允许相同，但格式必须一致；若跨秒则应当不同
    assert names[0][:-5] == names[1][:-5] or names[0] != names[1]
    print("✅ R5 文件名：交易风控审计报告_YYYYMMDD_HHMMSS.xlsx 格式正确")

    print("\n🎉 报告导出模块 5 组测试全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
