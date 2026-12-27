"""
app/services/report_service.py
==============================
异常清单 Excel 导出（GET /report/export）。

设计要点
  - 筛选口径与 GET /exceptions 完全一致：复用 exception_service.build_anomaly_query
    （batch_id / rule_id / risk_level / status / date_from / date_to）
  - 工作簿两个 Sheet：
      汇总     —— 导出信息 / 筛选条件 / 异常总数 / 风险等级分布 / 任务信息 /
                  风险等级分布饼图 / 按风险等级分列的三张明细表
                  （表1 高风险、表2 中风险、表3 低风险）
      异常明细 —— 异常ID、交易号/合同号、命中规则、风险等级、命中原因、
                  证据字段对比、建议核查动作、命中时间、处置状态与处置记录
    - 高风险行浅红底（FFC7CE）、中风险行浅黄底（FFEB9C），便于快速聚焦
  - 导出动作写审计日志：audit_log(action='report_export', target='report:exceptions')
  - 文件名带时间戳：交易风控审计报告_YYYYMMDD_HHMMSS.xlsx
"""
import io
import json
import math

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.chart import PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.models.anomaly import Anomaly
from app.models.anomaly_evidence import AnomalyEvidence
from app.models.audit_log import AuditLog
from app.models.detection_batch import DetectionBatch
from app.models.rule_def import RuleDef
from app.schemas.exception_schema import STATUS_LABELS
from app.services.exception_service import build_anomaly_query
from app.timeutil import format_local

# ---------- 展示文案 ----------
RISK_ORDER = ("HIGH", "MEDIUM", "LOW")
RISK_LABELS = {"HIGH": "高风险", "MEDIUM": "中风险", "LOW": "低风险"}
SOURCE_LABELS = {
    "contract": "合同",
    "declaration": "报关单",
    "payment": "收付款",
    "logistics": "物流单",
    "invoice": "发票",
    "approval": "审批单",
    "approval_record": "审批单",
}
BATCH_STATUS_LABELS = {"running": "执行中", "success": "成功", "failed": "失败"}

DETAIL_HEADERS = [
    "异常ID", "交易单号/合同号", "命中规则编号及名称", "风险等级",
    "命中原因描述", "证据字段对比", "建议核查动作", "命中时间",
    "处置状态", "处置人", "处置备注",
]
DETAIL_WIDTHS = [8, 24, 36, 10, 50, 54, 40, 20, 12, 10, 26]
SUMMARY_WIDTHS = [22, 16, 22, 22, 10, 12, 10, 24, 24, 22, 16, 16]

# 汇总页「按风险等级分类明细表」：5 个逻辑列横跨 A~L，保证正文有足够换行宽度
RISK_TABLE_COLUMNS: list[tuple[str, list[int]]] = [
    ("交易单号", [1]),
    ("触发规则", [2, 3]),
    ("命中原因", [4, 5, 6, 7]),
    ("证据对比", [8, 9]),
    ("建议动作", [10, 11, 12]),
]
RISK_TABLE_TITLES = {
    "HIGH": "表1：【高风险异常明细】",
    "MEDIUM": "表2：【中风险异常明细】",
    "LOW": "表3：【低风险异常明细】",
}

TITLE_FONT = Font(bold=True, size=14)
SECTION_FONT = Font(bold=True, size=11)
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="305496")
SECTION_FILL = PatternFill("solid", fgColor="D9E1F2")
HEADER_ALIGN = Alignment(horizontal="center", vertical="center")
WRAP_ALIGN = Alignment(vertical="top", wrap_text=True)
TOP_ALIGN = Alignment(vertical="top")
CENTER_ALIGN = Alignment(horizontal="center", vertical="top")

# 风险行底色：高风险浅红、中风险浅黄（低风险不着色）
RISK_ROW_FILLS = {
    "HIGH": PatternFill("solid", fgColor="FFC7CE"),
    "MEDIUM": PatternFill("solid", fgColor="FFEB9C"),
}
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)

# 证据字段 → 中文标签；同一字段在不同单据中含义不同，故按 (source_table, field) 优先
FIELD_LABELS: dict[tuple[str, str], str] = {
    ("contract", "contract_no"): "合同编号",
    ("contract", "contract_date"): "合同签订日期",
    ("contract", "customer_name"): "客户名称",
    ("contract", "customer_country"): "客户国别",
    ("contract", "supplier_name"): "供应商名称",
    ("contract", "supplier_country"): "供应商国别",
    ("contract", "amount"): "合同金额",
    ("contract", "currency"): "币种",
    ("contract", "product_desc"): "货物描述",
    ("contract", "approval_status"): "审批状态",
    ("declaration", "declaration_no"): "报关单号",
    ("declaration", "customs_date"): "海关放行日期",
    ("declaration", "trade_country"): "贸易国别",
    ("declaration", "customs_currency"): "报关币种",
    ("declaration", "declaration_amount"): "报关金额",
    ("declaration", "direction"): "进出口方向",
    ("payment", "payment_no"): "流水号",
    ("payment", "payment_date"): "收付日期",
    ("payment", "direction"): "收付方向",
    ("payment", "payer_name"): "付款方",
    ("payment", "payee_name"): "收款方",
    ("payment", "amount"): "结算金额",
    ("payment", "currency"): "币种",
    ("payment", "payment_method"): "支付方式",
    ("logistics", "shipment_no"): "提单号",
    ("logistics", "origin_port"): "起运港",
    ("logistics", "dest_port"): "目的港",
    ("logistics", "ship_date"): "发运日期",
    ("logistics", "arrival_date"): "到港日期",
    ("logistics", "transport_mode"): "运输方式",
    ("invoice", "invoice_no"): "发票号",
    ("invoice", "issue_date"): "开票日期",
    ("invoice", "issuer_name"): "开票方",
    ("invoice", "receiver_name"): "受票方",
    ("invoice", "amount"): "不含税金额",
    ("invoice", "tax_amount"): "税额",
    ("invoice", "total_amount"): "含税合计",
    ("approval_record", "approval_type"): "审批类型",
    ("approval_record", "approver"): "审批人",
    ("approval_record", "approve_date"): "审批日期",
    ("approval_record", "decision"): "决策",
    ("approval_record", "remark"): "审批备注",
    ("approval", "approval_type"): "审批类型",
    ("approval", "approver"): "审批人",
    ("approval", "approve_date"): "审批日期",
    ("approval", "decision"): "决策",
}
COMMON_FIELD_LABELS = {
    "id": "关联记录",
    "transaction_id": "交易号",
    "contract_no": "合同编号",
    "amount": "金额",
    "currency": "币种",
    "direction": "方向",
    "gross_margin_pct": "毛利率",
    "customer_share": "客户集中度",
    "date": "日期",
}


# ---------- 工具 ----------
def _s(value: Any) -> str:
    """值 → Excel 单元格字符串。"""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return format_local(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return f"{float(value):g}"
    return str(value)


def _status_label(status: Optional[str]) -> str:
    return STATUS_LABELS.get(status or "", status or "")


def _rule_meta(rule_map: dict[int, RuleDef], anomaly: Anomaly) -> tuple[str, str, str, str]:
    """规则编号 / 名称 / 规则说明 / 建议动作：rule_def 优先，回退 detail_json 快照。"""
    detail = anomaly.detail_json or {}
    rule = rule_map.get(anomaly.rule_id)
    if rule is not None:
        return (
            rule.rule_code,
            rule.rule_name,
            rule.description or str(detail.get("description") or ""),
            rule.suggestion or str(detail.get("suggestion") or ""),
        )
    return (
        str(detail.get("rule_code") or f"RULE_{anomaly.rule_id}"),
        str(detail.get("rule_name") or ""),
        str(detail.get("description") or ""),
        str(detail.get("suggestion") or ""),
    )


def _rule_label(anomaly: Anomaly, code: str, name: str) -> str:
    """命中规则编号及名称，如「规则03-有报关无付款（DECL_NO_PAYMENT）」。"""
    return f"规则{anomaly.rule_id:02d}-{name or '未命名规则'}（{code}）"


def _reason_text(anomaly: Anomaly, description: str) -> str:
    """命中原因描述：系统检测到…；违反规则要求：…。"""
    summary = (anomaly.summary or "").strip().rstrip("。")
    if summary:
        text = f"系统检测到：{summary}。"
    else:
        text = "系统检测到该笔业务命中风险规则。"
    if description:
        text += f"违反规则要求：{description.rstrip('。')}。"
    else:
        text += "违反规则要求。"
    return text


def _trigger_reason(anomaly: Anomaly, rule_name: str, rule_desc: str) -> str:
    """汇总页「命中原因」：写明触发的规则，如「触发规则03：合同金额为零但仍在执行」。"""
    summary = (anomaly.summary or "").strip().rstrip("。")
    if not summary:
        summary = rule_desc or rule_name or "命中该风险规则"
    text = f"触发规则{anomaly.rule_id:02d}：{summary}。"
    description = (rule_desc or "").strip().rstrip("。")
    if description and description not in summary:
        text += f"规则要求：{description}。"
    return text


def _field_label(source_table: Optional[str], field_name: Optional[str]) -> str:
    key = (source_table or "", field_name or "")
    if key in FIELD_LABELS:
        return FIELD_LABELS[key]
    return COMMON_FIELD_LABELS.get(field_name or "", field_name or "关联记录")


def _source_ref(source_no: Any, source_id: Any) -> str:
    """证据来源的单号；无单号时用 id，id 为 0 表示查无记录。"""
    if source_no:
        return str(source_no)
    return str(source_id) if source_id else "无单号"


def _evidence_piece(
    source_table: Optional[str],
    source_no: Any,
    source_id: Any,
    field_name: Optional[str],
    field_value: Any,
    description: Optional[str],
) -> str:
    """单条证据 → 「[合同 CT-001] 合同金额:0（说明）」。"""
    source = SOURCE_LABELS.get(source_table or "", source_table or "关联单据")
    ref = _source_ref(source_no, source_id)
    ref = "无记录" if not source_no and not source_id else ref
    label = _field_label(source_table, field_name)
    value = _s(field_value)
    piece = f"[{source} {ref}] {label}:{value if value else '空'}"
    if description:
        piece += f"（{description}）"
    return piece


def _evidence_compare(rows: list[AnomalyEvidence], detail: dict) -> str:
    """证据字段对比：拼成「字段:值 | 字段:值」；无落库证据时回退 detail_json.evidence。"""
    if rows:
        return " | ".join(
            _evidence_piece(
                e.source_table, e.source_no, e.source_id,
                e.field_name, e.field_value, e.description,
            )
            for e in rows
        )

    items = [e for e in (detail.get("evidence") or []) if isinstance(e, dict)]
    return " | ".join(
        _evidence_piece(
            e.get("source_table"), e.get("source_no"), e.get("source_id"),
            e.get("field_name"), e.get("field_value"), e.get("description"),
        )
        for e in items
    )


def _contract_ref(anomaly: Anomaly, rows: list[AnomalyEvidence], detail: dict) -> str:
    """交易单号/合同号：交易号 + 证据链中的合同编号（如有）。"""
    contract_no = ""
    for e in rows:
        if e.source_table == "contract" and e.source_no:
            contract_no = str(e.source_no)
            break
        if e.field_name == "contract_no" and e.field_value:
            contract_no = _s(e.field_value)
            break
    if not contract_no:
        for e in detail.get("evidence") or []:
            if not isinstance(e, dict):
                continue
            if e.get("source_table") == "contract" and e.get("source_no"):
                contract_no = str(e.get("source_no"))
                break
            if e.get("field_name") == "contract_no" and e.get("field_value"):
                contract_no = _s(e.get("field_value"))
                break

    tx = anomaly.transaction_id or ""
    return f"{tx} / {contract_no}" if contract_no else tx


def _filters_text(filters: dict[str, Any]) -> str:
    """筛选条件 → 一行说明。"""
    labels = {
        "batch_id": "任务ID",
        "rule_id": "规则编号",
        "risk_level": "风险等级",
        "status": "处置状态",
        "date_from": "命中时间起",
        "date_to": "命中时间止",
    }
    parts = []
    for key, label in labels.items():
        value = filters.get(key)
        if value is None or value == "":
            continue
        if key == "status":
            value = _status_label(str(value))
        parts.append(f"{label}={value}")
    return "；".join(parts) if parts else "全部"


# ---------- 样式 ----------
def _section(ws, row: int, title: str, span: int) -> int:
    ws.cell(row=row, column=1, value=title).font = SECTION_FONT
    for col in range(1, span + 1):
        ws.cell(row=row, column=col).fill = SECTION_FILL
    return row + 1


def _header_row(ws, row: int, headers: list[str]) -> int:
    for col, title in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=title)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGN
    return row + 1


def _write_span(
    ws,
    row: int,
    cols: list[int],
    value: Any,
    *,
    font: Optional[Font] = None,
    fill: Optional[PatternFill] = None,
    alignment: Optional[Alignment] = None,
) -> None:
    """
    在 cols 首尾构成的合并区域内写入内容。

    合并区域需逐格设置底色/边框，否则 Excel 中只有左上角单元格带样式，
    导出的表格看起来会断色。
    """
    start, end = min(cols), max(cols)
    if end > start:
        ws.merge_cells(start_row=row, start_column=start, end_row=row, end_column=end)
    for col in range(start, end + 1):
        cell = ws.cell(row=row, column=col)
        cell.border = THIN_BORDER
        if fill is not None:
            cell.fill = fill
        if alignment is not None:
            cell.alignment = alignment
        if font is not None:
            cell.font = font
    ws.cell(row=row, column=start, value=value)


# ---------- 汇总 Sheet ----------
def _build_risk_subtable(
    ws,
    start_row: int,
    level: str,
    items: list[Anomaly],
    rule_map: dict[int, RuleDef],
    evidence_map: dict[int, list[AnomalyEvidence]],
) -> int:
    """
    汇总页「按风险等级分类明细表」：标题行 + 5 列表头 + 数据行。

    高风险数据行浅红底、中风险浅黄底、低风险白底；正文自动换行并按内容估算行高。
    返回下一张表可用的起始行（表间留一空行）。
    """
    span = len(SUMMARY_WIDTHS)
    fill = RISK_ROW_FILLS.get(level)

    # 表标题（横跨 A~L）
    _write_span(
        ws, start_row, [1, span], RISK_TABLE_TITLES[level],
        font=SECTION_FONT, fill=SECTION_FILL,
        alignment=Alignment(horizontal="left", vertical="center"),
    )
    ws.row_dimensions[start_row].height = 20
    row = start_row + 1

    # 表头
    for title, cols in RISK_TABLE_COLUMNS:
        _write_span(ws, row, cols, title, font=HEADER_FONT, fill=HEADER_FILL, alignment=HEADER_ALIGN)
    ws.row_dimensions[row].height = 22
    row += 1

    if not items:
        _write_span(
            ws, row, [1, span], "无该等级异常记录。",
            alignment=Alignment(horizontal="center", vertical="center"),
        )
        return row + 2

    for anomaly in items:
        rule_code, rule_name, rule_desc, suggestion = _rule_meta(rule_map, anomaly)
        evidence_rows = evidence_map.get(anomaly.id, [])
        detail = anomaly.detail_json or {}

        tx_ref = _contract_ref(anomaly, evidence_rows, detail)
        rule_label = _rule_label(anomaly, rule_code, rule_name)
        reason = _trigger_reason(anomaly, rule_name, rule_desc)
        evidence = _evidence_compare(evidence_rows, detail)
        action = suggestion or "按规则要求复核相关单据并补充核查记录"

        values = [
            (tx_ref, [1], CENTER_ALIGN),
            (rule_label, [2, 3], WRAP_ALIGN),
            (reason, [4, 5, 6, 7], WRAP_ALIGN),
            (evidence, [8, 9], WRAP_ALIGN),
            (action, [10, 11, 12], WRAP_ALIGN),
        ]
        for value, cols, alignment in values:
            _write_span(ws, row, cols, value, fill=fill, alignment=alignment)

        # 合并单元格不会自动撑高：按各列可用字符宽度估算行高
        lines = max(
            1,
            math.ceil(len(tx_ref) / 20),
            math.ceil(len(rule_label) / 34),
            math.ceil(len(reason) / 46),
            math.ceil(len(evidence) / 40),
            math.ceil(len(action) / 46),
        )
        ws.row_dimensions[row].height = min(160, 16 * lines + 4)
        row += 1

    return row + 1


def _build_summary(
    ws,
    export_time: datetime,
    filters: dict[str, Any],
    total: int,
    risk_counts: dict[str, int],
    batches: list[DetectionBatch],
    anomalies: list[Anomaly],
    rule_map: dict[int, RuleDef],
    evidence_map: dict[int, list[AnomalyEvidence]],
) -> None:
    ws.title = "汇总"
    ws.sheet_view.showGridLines = False
    ws["A1"] = "交易风控审计报告"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = "导出时间"
    ws["B2"] = export_time.strftime("%Y-%m-%d %H:%M:%S")
    ws["A3"] = "筛选条件"
    ws["B3"] = _filters_text(filters)

    row = 5
    row = _section(ws, row, "一、异常总数", 3)
    ws.cell(row=row, column=1, value="异常总数")
    ws.cell(row=row, column=2, value=total)
    row += 2

    row = _section(ws, row, "二、风险等级分布", 3)
    risk_header_row = row
    row = _header_row(ws, row, ["风险等级", "数量", "占比"])
    for level in RISK_ORDER:
        count = risk_counts.get(level, 0)
        ws.cell(row=row, column=1, value=RISK_LABELS[level])
        ws.cell(row=row, column=2, value=count)
        ws.cell(row=row, column=3, value=f"{count / total:.2%}" if total else "0.00%")
        row += 1
    row += 1

    row = _section(ws, row, "三、任务信息", 7)
    row = _header_row(
        ws, row,
        ["任务ID", "触发方式", "开始时间", "结束时间", "状态", "交易总数", "命中数"],
    )
    if not batches:
        ws.cell(row=row, column=1, value="无")
    for batch in batches:
        ws.cell(row=row, column=1, value=batch.id)
        ws.cell(row=row, column=2, value=batch.triggered_by or "")
        ws.cell(row=row, column=3, value=_s(batch.started_at))
        ws.cell(row=row, column=4, value=_s(batch.finished_at))
        ws.cell(row=row, column=5, value=BATCH_STATUS_LABELS.get(batch.status or "", batch.status or ""))
        ws.cell(row=row, column=6, value=batch.total_transactions or 0)
        ws.cell(row=row, column=7, value=batch.hit_count or 0)
        row += 1

    for col, width in enumerate(SUMMARY_WIDTHS, 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    # 四、风险等级分布图（饼图，放在汇总结尾，数据源为上面的分布表）
    row = _section(ws, row + 1, "四、风险等级分布图", 3)
    chart = PieChart()
    chart.title = "风险等级分布"
    chart.add_data(
        Reference(ws, min_col=2, min_row=risk_header_row, max_row=risk_header_row + 3),
        titles_from_data=True,
    )
    chart.set_categories(
        Reference(ws, min_col=1, min_row=risk_header_row + 1, max_row=risk_header_row + 3)
    )
    chart.height = 8.5
    chart.width = 15
    chart.dataLabels = DataLabelList()
    chart.dataLabels.showPercent = True
    chart.dataLabels.showVal = True
    chart_anchor_row = row
    ws.add_chart(chart, f"A{chart_anchor_row}")

    # 五、按风险等级分类明细（三张表）
    # 8.5cm 饼图约占用 16 行，锚点后留 19 行再写表格，避免图表遮挡表格内容
    row = chart_anchor_row + 19
    row = _section(ws, row, "五、按风险等级分类明细", len(SUMMARY_WIDTHS))
    row += 1
    for level in RISK_ORDER:
        items = [a for a in anomalies if a.risk_level == level]
        row = _build_risk_subtable(ws, row, level, items, rule_map, evidence_map)


# ---------- 明细 Sheet ----------
def _build_detail(
    ws,
    anomalies: list[Anomaly],
    rule_map: dict[int, RuleDef],
    evidence_map: dict[int, list[AnomalyEvidence]],
) -> None:
    ws.title = "异常明细"
    ws.sheet_view.showGridLines = False
    row = _header_row(ws, 1, DETAIL_HEADERS)
    ws.row_dimensions[1].height = 28

    for anomaly in anomalies:
        rule_code, rule_name, rule_desc, suggestion = _rule_meta(rule_map, anomaly)
        evidence_rows = evidence_map.get(anomaly.id, [])
        detail = anomaly.detail_json or {}

        reason = _reason_text(anomaly, rule_desc)
        evidence = _evidence_compare(evidence_rows, detail)

        values = [
            anomaly.id,
            _contract_ref(anomaly, evidence_rows, detail),
            _rule_label(anomaly, rule_code, rule_name),
            RISK_LABELS.get(anomaly.risk_level, anomaly.risk_level),
            reason,
            evidence,
            suggestion or "按规则要求复核相关单据并补充核查记录",
            _s(anomaly.created_at),
            _status_label(anomaly.status),
            anomaly.assignee or "",
            anomaly.remark or "",
        ]

        fill = RISK_ROW_FILLS.get(anomaly.risk_level)
        for col, value in enumerate(values, 1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = THIN_BORDER
            if col in (1, 4, 9):
                cell.alignment = CENTER_ALIGN
            elif col in (2, 3, 5, 6, 7, 11):
                cell.alignment = WRAP_ALIGN
            else:
                cell.alignment = TOP_ALIGN
            if fill is not None:
                cell.fill = fill
        if fill is not None:
            ws.cell(row=row, column=4).font = Font(bold=True)

        # 依据内容长度估算行高，避免换行文本被裁切
        lines = max(
            1,
            math.ceil(len(reason) / 26),
            math.ceil(len(evidence) / 30),
            math.ceil(len(suggestion or "") / 20),
        )
        ws.row_dimensions[row].height = min(150, 16 * lines + 4)
        row += 1

    for col, width in enumerate(DETAIL_WIDTHS, 1):
        ws.column_dimensions[get_column_letter(col)].width = width

    ws.freeze_panes = "A2"
    if anomalies:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(DETAIL_HEADERS))}{len(anomalies) + 1}"


# ---------- 主流程 ----------
def build_exception_report(
    db: Session,
    batch_id: Optional[int] = None,
    rule_id: Optional[int] = None,
    risk_level: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> tuple[bytes, str, int]:
    """
    生成异常清单 Excel。

    返回：(xlsx 字节流, 文件名, 异常总数)。
    筛选参数非法时抛 ExceptionValidationError(4003)。
    """
    filters = {
        "batch_id": batch_id,
        "rule_id": rule_id,
        "risk_level": risk_level.strip().upper() if risk_level else None,
        "status": status,
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
    }

    q = build_anomaly_query(
        db,
        batch_id=batch_id,
        rule_id=rule_id,
        risk_level=risk_level,
        status=status,
        date_from=date_from,
        date_to=date_to,
    )
    anomalies = q.order_by(Anomaly.created_at.desc(), Anomaly.id.desc()).all()
    total = len(anomalies)

    rule_map = {r.id: r for r in db.query(RuleDef).all()}

    # ---- 证据批量查 ----
    evidence_map: dict[int, list[AnomalyEvidence]] = {}
    ids = [a.id for a in anomalies]
    if ids:
        for e in (
            db.query(AnomalyEvidence)
            .filter(AnomalyEvidence.anomaly_id.in_(ids))
            .order_by(AnomalyEvidence.id.asc())
            .all()
        ):
            evidence_map.setdefault(e.anomaly_id, []).append(e)

    # ---- 任务信息 ----
    batch_ids = sorted({a.batch_id for a in anomalies})
    batches = (
        db.query(DetectionBatch)
        .filter(DetectionBatch.id.in_(batch_ids))
        .order_by(DetectionBatch.id.asc())
        .all()
        if batch_ids else []
    )

    # ---- 风险等级分布 ----
    risk_counts = {level: 0 for level in RISK_ORDER}
    for a in anomalies:
        risk_counts[a.risk_level] = risk_counts.get(a.risk_level, 0) + 1

    # ---- 生成工作簿 ----
    export_time = datetime.now()
    wb = Workbook()
    _build_summary(
        wb.active,
        export_time=export_time,
        filters=filters,
        total=total,
        risk_counts=risk_counts,
        batches=batches,
        anomalies=anomalies,
        rule_map=rule_map,
        evidence_map=evidence_map,
    )
    _build_detail(wb.create_sheet("异常明细"), anomalies, rule_map, evidence_map)

    buf = io.BytesIO()
    wb.save(buf)
    content = buf.getvalue()

    filename = f"交易风控审计报告_{export_time.strftime('%Y%m%d_%H%M%S')}.xlsx"

    # ---- 审计日志（导出动作留痕） ----
    db.add(AuditLog(
        actor="system",
        action="report_export",
        target="report:exceptions",
        detail=json.dumps(
            {
                "filename": filename,
                "total": total,
                "batch_ids": batch_ids,
                "filters": filters,
                "risk_distribution": risk_counts,
                "file_size": len(content),
            },
            ensure_ascii=False,
        ),
    ))
    db.commit()

    return content, filename, total
