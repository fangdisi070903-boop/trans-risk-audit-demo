#!/usr/bin/env python3
"""
fill_test_excel.py
==================
读取当前目录下的 5 个业务模板（合同 / 报关 / 发票 / 物流 / 资金），
自动填入 10 笔交易的测试数据，另存为「测试数据_*.xlsx」，不会覆盖原模板。

数据设计
  第 1 笔  TX-2026-0001  完全正常：客户独立、金额 150,000 全额匹配、四流一致
  第 2 笔  TX-2026-0002  完全正常：客户独立、金额 150,000 全额匹配、四流一致
  第 3 笔  TX-2026-0003  报关 2026-05-01，合同签订 2026-06-01  → 规则02 合同晚于报关
  第 4 笔  TX-2026-0004  合同/报关/物流/发票齐全，资金表故意不填 → 规则03 有报关无付款
  第 5 笔  TX-2026-0005  报关 10,000，发票只开 8,000，实收 10,000 → 规则06 实收超过发票金额
  第 6~10 笔  干净的正常数据（客户各不相同、金额 150,000），
             用于把「前五大客户占比」稀释到 55.15% < 60%，避免规则10 误报

  ⚠ 10 位客户两两不同；若只保留 5 笔，前5大必然 = 100%，规则10 一定命中。

用法
  1) 需先安装依赖：pip3 install openpyxl
  2) 把 5 个模板和本脚本放在同一目录，执行：
       python3 fill_test_excel.py
     也可指定目录：python3 fill_test_excel.py /path/to/templates
  3) 目录下会生成：测试数据_合同.xlsx / 测试数据_报关.xlsx / 测试数据_发票.xlsx /
     测试数据_物流.xlsx / 测试数据_资金.xlsx（若存在审批模板，会额外生成 测试数据_审批.xlsx）

说明
  - 表头匹配同时支持模板里的中文表头（合同编号 / 报关日期 / 含税合计 …）和英文字段名
  - 模板第 2 行如果是示例数据，会被自动清掉后重新写入 5 行
  - 审批文件不是必须：若缺失，规则12「决策审批与系统留痕缺失」会对 5 笔已批准合同各命中 1 条
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

# ------------------------------------------------------------
# 1. 模板文件 → 输出文件
# ------------------------------------------------------------
TEMPLATES: dict[str, tuple[str, str]] = {
    "contract":  ("合同模板.xlsx", "测试数据_合同.xlsx"),
    "customs":   ("报关模板.xlsx", "测试数据_报关.xlsx"),
    "invoice":   ("发票模板.xlsx", "测试数据_发票.xlsx"),
    "logistics": ("物流模板.xlsx", "测试数据_物流.xlsx"),
    "payment":   ("资金模板.xlsx", "测试数据_资金.xlsx"),
}
APPROVAL_TEMPLATES = ("审批模板.xlsx", "审批模版.xlsx")
APPROVAL_OUTPUT = "测试数据_审批.xlsx"

# ------------------------------------------------------------
# 2. 表头别名 → 数据库字段（与后端 import_service.HEADER_ALIASES 对齐）
# ------------------------------------------------------------
ALIASES: dict[str, dict[str, str]] = {
    "contract": {
        "合同编号": "contract_no", "合同号": "contract_no", "contract_no": "contract_no",
        "transaction_id": "transaction_id", "交易号": "transaction_id",
        "合同签订日期": "contract_date", "合同日期": "contract_date", "contract_date": "contract_date",
        "客户名称": "customer_name", "客户": "customer_name", "customer_name": "customer_name",
        "客户国别": "customer_country", "customer_country": "customer_country",
        "供应商名称": "supplier_name", "供应商": "supplier_name", "supplier_name": "supplier_name",
        "供应商国别": "supplier_country", "supplier_country": "supplier_country",
        "合同金额": "amount", "金额": "amount", "amount": "amount",
        "币种": "currency", "currency": "currency",
        "货描": "product_desc", "product_desc": "product_desc",
        "审批状态": "approval_status", "approval_status": "approval_status",
    },
    "customs": {
        "报关单号": "declaration_no", "报关单": "declaration_no", "declaration_no": "declaration_no",
        "transaction_id": "transaction_id", "交易号": "transaction_id",
        "合同编号": "contract_no", "合同号": "contract_no", "contract_no": "contract_no",
        "海关放行日期": "customs_date", "报关日期": "customs_date", "customs_date": "customs_date",
        "贸易国别": "trade_country", "trade_country": "trade_country",
        "报关币种": "customs_currency", "币种": "customs_currency",
        "customs_currency": "customs_currency",
        "报关金额": "declaration_amount", "declaration_amount": "declaration_amount",
        "方向": "direction", "进出口方向": "direction", "direction": "direction",
    },
    "logistics": {
        "transaction_id": "transaction_id", "交易号": "transaction_id",
        "提单号": "shipment_no", "运单号": "shipment_no", "shipment_no": "shipment_no",
        "起运港": "origin_port", "origin_port": "origin_port",
        "目的港": "dest_port", "dest_port": "dest_port",
        "发运日期": "ship_date", "ship_date": "ship_date",
        "到港日期": "arrival_date", "arrival_date": "arrival_date",
        "运输方式": "transport_mode", "transport_mode": "transport_mode",
    },
    "payment": {
        "流水号": "payment_no", "payment_no": "payment_no",
        "transaction_id": "transaction_id", "交易号": "transaction_id",
        "合同编号": "contract_no", "合同号": "contract_no", "contract_no": "contract_no",
        "收付日期": "payment_date", "payment_date": "payment_date",
        "方向": "direction", "收付方向": "direction", "direction": "direction",
        "付款方": "payer_name", "payer_name": "payer_name",
        "收款方": "payee_name", "payee_name": "payee_name",
        "金额": "amount", "amount": "amount",
        "币种": "currency", "currency": "currency",
        "支付方式": "payment_method", "payment_method": "payment_method",
    },
    "invoice": {
        "发票号": "invoice_no", "invoice_no": "invoice_no",
        "transaction_id": "transaction_id", "交易号": "transaction_id",
        "开票日期": "issue_date", "issue_date": "issue_date",
        "开票方": "issuer_name", "issuer_name": "issuer_name",
        "受票方": "receiver_name", "receiver_name": "receiver_name",
        "不含税金额": "amount", "金额": "amount", "amount": "amount",
        "税额": "tax_amount", "tax_amount": "tax_amount",
        "含税合计": "total_amount", "total_amount": "total_amount",
    },
    "approval": {
        "transaction_id": "transaction_id", "交易号": "transaction_id",
        "合同编号": "contract_no", "合同号": "contract_no", "contract_no": "contract_no",
        "审批类型": "approval_type", "approval_type": "approval_type",
        "审批人": "approver", "approver": "approver",
        "审批日期": "approve_date", "approve_date": "approve_date",
        "决策": "decision", "decision": "decision",
        "备注": "remark", "remark": "remark",
    },
}

# ------------------------------------------------------------
# 3. 10 笔交易主数据
# ------------------------------------------------------------
TRANSACTIONS = [
    # ---- 第 1 笔：绝对干净（客户独立 / 金额 150,000 四流完全一致）----
    dict(
        tx="TX-2026-0001", contract_no="HT-2026-0001",
        customer="Nordwind Maschinenbau AG", customer_country="德国",
        supplier="宁波海天精密部件有限公司", supplier_country="中国",
        product="液压泵总成 Hydraulic Pump Assembly",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 3, 2),
        declaration_no="BG-2026-0001", customs_date=date(2026, 3, 12),
        trade_country="德国", declaration_amount=150000.00,
        shipment_no="BL-2026-0001", origin_port="上海港", dest_port="汉堡港",
        ship_date=date(2026, 3, 15), arrival_date=date(2026, 3, 28), transport_mode="海运",
        invoice_no="FP-2026-0001", invoice_date=date(2026, 3, 16), invoice_total=150000.00,
        payment_no="SK-2026-0001", payment_date=date(2026, 4, 10), payment_amount=150000.00,
    ),
    # ---- 第 2 笔：绝对干净（客户独立 / 金额 150,000 四流完全一致）----
    dict(
        tx="TX-2026-0002", contract_no="HT-2026-0002",
        customer="Pacific Rim Metals Pte Ltd", customer_country="新加坡",
        supplier="无锡华光电子科技有限公司", supplier_country="中国",
        product="工业传感器 Industrial Sensors",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 3, 20),
        declaration_no="BG-2026-0002", customs_date=date(2026, 3, 30),
        trade_country="新加坡", declaration_amount=150000.00,
        shipment_no="BL-2026-0002", origin_port="宁波港", dest_port="新加坡港",
        ship_date=date(2026, 4, 2), arrival_date=date(2026, 4, 9), transport_mode="海运",
        invoice_no="FP-2026-0002", invoice_date=date(2026, 4, 1), invoice_total=150000.00,
        payment_no="SK-2026-0002", payment_date=date(2026, 4, 20), payment_amount=150000.00,
    ),
    # 异常 1：报关 05-01 早于合同签订 06-01（倒签）
    dict(
        tx="TX-2026-0003", contract_no="HT-2026-0003",
        customer="Kyoto Seiko Co., Ltd.", customer_country="日本",
        supplier="深圳市联创精密模具有限公司", supplier_country="中国",
        product="精密模具 Precision Mould",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 6, 1),   # ← 晚于报关日期（异常点）
        declaration_no="BG-2026-0003", customs_date=date(2026, 5, 1),
        trade_country="日本", declaration_amount=150000.00,
        shipment_no="BL-2026-0003", origin_port="深圳港", dest_port="大阪港",
        ship_date=date(2026, 5, 5), arrival_date=date(2026, 5, 12), transport_mode="海运",
        invoice_no="FP-2026-0003", invoice_date=date(2026, 5, 10), invoice_total=150000.00,
        payment_no="SK-2026-0003", payment_date=date(2026, 5, 20), payment_amount=150000.00,
    ),
    # 异常 2：其他单据齐全，资金表没有这一笔
    dict(
        tx="TX-2026-0004", contract_no="HT-2026-0004",
        customer="Van Dijk Trading B.V.", customer_country="荷兰",
        supplier="青岛远洋化工有限公司", supplier_country="中国",
        product="工业润滑油 Industrial Lubricant",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 7, 1),
        declaration_no="BG-2026-0004", customs_date=date(2026, 7, 10),
        trade_country="荷兰", declaration_amount=150000.00,
        shipment_no="BL-2026-0004", origin_port="青岛港", dest_port="鹿特丹港",
        ship_date=date(2026, 7, 16), arrival_date=date(2026, 7, 30), transport_mode="海运",
        invoice_no="FP-2026-0004", invoice_date=date(2026, 7, 12), invoice_total=150000.00,
        payment_no=None, payment_date=None, payment_amount=None,   # 故意缺失
    ),
    # 异常 3：报关 10000，发票只开 8000，实收 10000
    dict(
        tx="TX-2026-0005", contract_no="HT-2026-0005",
        customer="Maple Ridge Trading Inc.", customer_country="加拿大",
        supplier="佛山市顺德区金鹏家电有限公司", supplier_country="中国",
        product="商用咖啡机 Commercial Coffee Machine",
        amount=10000.00, currency="USD",
        contract_date=date(2026, 8, 3),
        declaration_no="BG-2026-0005", customs_date=date(2026, 8, 12),
        trade_country="加拿大", declaration_amount=10000.00,
        shipment_no="BL-2026-0005", origin_port="广州港", dest_port="温哥华港",
        ship_date=date(2026, 8, 15), arrival_date=date(2026, 8, 29), transport_mode="海运",
        invoice_no="FP-2026-0005", invoice_date=date(2026, 8, 16), invoice_total=8000.00,
        payment_no="SK-2026-0005", payment_date=date(2026, 9, 1), payment_amount=10000.00,
    ),
    # ---- 第 6~10 笔：干净数据，仅用于稀释「客户集中度」----
    dict(
        tx="TX-2026-0006", contract_no="HT-2026-0006",
        customer="Aurora Handels GmbH", customer_country="奥地利",
        supplier="苏州工业园区赫联电子有限公司", supplier_country="中国",
        product="伺服驱动器 Servo Drive",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 2, 5),
        declaration_no="BG-2026-0006", customs_date=date(2026, 2, 15),
        trade_country="奥地利", declaration_amount=150000.00,
        shipment_no="BL-2026-0006", origin_port="上海港", dest_port="安特卫普港",
        ship_date=date(2026, 2, 18), arrival_date=date(2026, 3, 2), transport_mode="海运",
        invoice_no="FP-2026-0006", invoice_date=date(2026, 2, 19), invoice_total=150000.00,
        payment_no="SK-2026-0006", payment_date=date(2026, 3, 5), payment_amount=150000.00,
    ),
    dict(
        tx="TX-2026-0007", contract_no="HT-2026-0007",
        customer="Siam Precision Co., Ltd.", customer_country="泰国",
        supplier="东莞市恒昌五金制品有限公司", supplier_country="中国",
        product="精密五金件 Precision Hardware",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 4, 8),
        declaration_no="BG-2026-0007", customs_date=date(2026, 4, 18),
        trade_country="泰国", declaration_amount=150000.00,
        shipment_no="BL-2026-0007", origin_port="宁波港", dest_port="林查班港",
        ship_date=date(2026, 4, 21), arrival_date=date(2026, 5, 3), transport_mode="海运",
        invoice_no="FP-2026-0007", invoice_date=date(2026, 4, 22), invoice_total=150000.00,
        payment_no="SK-2026-0007", payment_date=date(2026, 5, 8), payment_amount=150000.00,
    ),
    dict(
        tx="TX-2026-0008", contract_no="HT-2026-0008",
        customer="Nordic Marine AS", customer_country="挪威",
        supplier="烟台海德精密机械有限公司", supplier_country="中国",
        product="船用液压阀 Marine Hydraulic Valve",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 5, 6),
        declaration_no="BG-2026-0008", customs_date=date(2026, 5, 16),
        trade_country="挪威", declaration_amount=150000.00,
        shipment_no="BL-2026-0008", origin_port="大连港", dest_port="奥斯陆港",
        ship_date=date(2026, 5, 19), arrival_date=date(2026, 6, 1), transport_mode="海运",
        invoice_no="FP-2026-0008", invoice_date=date(2026, 5, 20), invoice_total=150000.00,
        payment_no="SK-2026-0008", payment_date=date(2026, 6, 5), payment_amount=150000.00,
    ),
    dict(
        tx="TX-2026-0009", contract_no="HT-2026-0009",
        customer="Blue Horizon Ltd.", customer_country="英国",
        supplier="杭州锐驰自动化有限公司", supplier_country="中国",
        product="工业控制器 Industrial Controller",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 9, 2),
        declaration_no="BG-2026-0009", customs_date=date(2026, 9, 12),
        trade_country="英国", declaration_amount=150000.00,
        shipment_no="BL-2026-0009", origin_port="天津港", dest_port="费利克斯托港",
        ship_date=date(2026, 9, 15), arrival_date=date(2026, 9, 27), transport_mode="海运",
        invoice_no="FP-2026-0009", invoice_date=date(2026, 9, 16), invoice_total=150000.00,
        payment_no="SK-2026-0009", payment_date=date(2026, 10, 8), payment_amount=150000.00,
    ),
    dict(
        tx="TX-2026-0010", contract_no="HT-2026-0010",
        customer="Andes Copper S.A.", customer_country="智利",
        supplier="常州市华威电机有限公司", supplier_country="中国",
        product="防爆电机 Explosion-proof Motor",
        amount=150000.00, currency="USD",
        contract_date=date(2026, 10, 6),
        declaration_no="BG-2026-0010", customs_date=date(2026, 10, 16),
        trade_country="智利", declaration_amount=150000.00,
        shipment_no="BL-2026-0010", origin_port="厦门港", dest_port="瓦尔帕莱索港",
        ship_date=date(2026, 10, 19), arrival_date=date(2026, 10, 31), transport_mode="海运",
        invoice_no="FP-2026-0010", invoice_date=date(2026, 10, 20), invoice_total=150000.00,
        payment_no="SK-2026-0010", payment_date=date(2026, 11, 6), payment_amount=150000.00,
    ),
]


# ------------------------------------------------------------
# 4. 每个单据类型的一行数据
# ------------------------------------------------------------
def _invoice_split(total: float) -> tuple[float, float]:
    """含税合计 → (不含税金额, 税额)，按 13% 税率拆分。"""
    net = round(total / 1.13, 2)
    return net, round(total - net, 2)


def build_row(data_type: str, t: dict) -> dict:
    if data_type == "contract":
        return {
            "contract_no": t["contract_no"], "transaction_id": t["tx"],
            "contract_date": t["contract_date"], "customer_name": t["customer"],
            "customer_country": t["customer_country"],
            "supplier_name": t["supplier"], "supplier_country": t["supplier_country"],
            "amount": t["amount"], "currency": t["currency"],
            "product_desc": t["product"], "approval_status": "approved",
        }
    if data_type == "customs":
        return {
            "declaration_no": t["declaration_no"], "transaction_id": t["tx"],
            "contract_no": t["contract_no"], "customs_date": t["customs_date"],
            "trade_country": t["trade_country"], "customs_currency": t["currency"],
            "declaration_amount": t["declaration_amount"], "direction": "export",
        }
    if data_type == "logistics":
        return {
            "transaction_id": t["tx"], "shipment_no": t["shipment_no"],
            "origin_port": t["origin_port"], "dest_port": t["dest_port"],
            "ship_date": t["ship_date"], "arrival_date": t["arrival_date"],
            "transport_mode": t["transport_mode"],
        }
    if data_type == "invoice":
        net, tax = _invoice_split(t["invoice_total"])
        return {
            "invoice_no": t["invoice_no"], "transaction_id": t["tx"],
            "issue_date": t["invoice_date"],
            "issuer_name": t["supplier"], "receiver_name": t["customer"],
            "amount": net, "tax_amount": tax, "total_amount": t["invoice_total"],
        }
    if data_type == "payment":
        if not t["payment_no"]:
            return {}  # 第 4 笔：资金表不填
        return {
            "payment_no": t["payment_no"], "transaction_id": t["tx"],
            "contract_no": t["contract_no"], "payment_date": t["payment_date"],
            "direction": "receive",
            "payer_name": t["customer"], "payee_name": t["supplier"],
            "amount": t["payment_amount"], "currency": t["currency"],
            "payment_method": "电汇 T/T",
        }
    if data_type == "approval":
        if t["tx"] == "TX-2026-0004":
            return {}  # 第 4 笔故意缺失审批 → 规则12
        return {
            "transaction_id": t["tx"], "contract_no": t["contract_no"],
            "approval_type": "合同审批", "approver": "王立群",
            "approve_date": t["contract_date"], "decision": "approve",
            "remark": "测试数据-合同审批",
        }
    raise ValueError(f"未知数据类型：{data_type}")


# ------------------------------------------------------------
# 5. 模板填充
# ------------------------------------------------------------
def locate_headers(ws, aliases: dict[str, str]) -> tuple[int, dict[int, str]]:
    """在前 6 行里找表头行，返回 (行号, {列号: 字段名})。"""
    for row_idx in range(1, min(ws.max_row, 6) + 1):
        mapping: dict[int, str] = {}
        for cell in ws[row_idx]:
            text = str(cell.value).strip() if cell.value is not None else ""
            if text in aliases:
                mapping[cell.column] = aliases[text]
        if len(mapping) >= 2:
            return row_idx, mapping
    raise ValueError(
        f"未识别到表头（前 6 行需至少包含 2 个已知列名，如 {list(aliases)[:3]}）"
    )


def fill_template(data_type: str, template: Path, output: Path) -> None:
    wb = load_workbook(template)
    ws = wb.active
    header_row, columns = locate_headers(ws, ALIASES[data_type])

    # 清掉表头以下的示例行 / 旧数据
    if ws.max_row > header_row:
        ws.delete_rows(header_row + 1, ws.max_row - header_row)

    row_idx = header_row
    for t in TRANSACTIONS:
        values = build_row(data_type, t)
        if not values:          # 第 4 笔资金行跳过
            continue
        row_idx += 1
        for col, field in columns.items():
            if field not in values:
                continue
            cell = ws.cell(row=row_idx, column=col, value=values[field])
            if isinstance(values[field], date):
                cell.number_format = "yyyy-mm-dd"

    wb.save(output)


def main() -> int:
    base = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.cwd()

    def _find(name: str) -> Path | None:
        """模板名兼容「模板 / 模版」两种写法。"""
        for candidate in (name, name.replace("模板", "模版")):
            p = base / candidate
            if p.exists():
                return p
        return None

    missing = [name for name, _ in TEMPLATES.values() if _find(name) is None]
    if missing:
        print("缺少模板文件（请与脚本放在同一目录，或通过参数指定目录）：")
        for name in missing:
            print(f"  - {base / name}")
        return 1

    print(f"模板目录：{base}")
    for data_type, (template_name, output_name) in TEMPLATES.items():
        tpl = _find(template_name)
        fill_template(data_type, tpl, base / output_name)
        print(f"  {tpl.name}  →  {output_name}")

    approval_tpl = next(
        (base / name for name in APPROVAL_TEMPLATES if (base / name).exists()), None
    )
    if approval_tpl is None:
        approval_tpl = _find(APPROVAL_TEMPLATES[0])
    if approval_tpl:
        fill_template("approval", approval_tpl, base / APPROVAL_OUTPUT)
        print(f"  {approval_tpl.name}  →  {APPROVAL_OUTPUT}")
    else:
        print("  未找到审批模板：请运行 gen_approval_test_excel.py 单独生成审批文件")

    print("\n完成，共生成 10 笔交易。预期仅命中：")
    print("  规则02 合同晚于报关           → TX-2026-0003")
    print("  规则03 有报关无付款           → TX-2026-0004")
    print("  规则06 实收超过发票金额       → TX-2026-0005（实收 10000 / 发票 8000）")
    print("  规则12 决策审批留痕缺失       → TX-2026-0004（审批文件中刻意缺失）")
    print("  规则10 客户集中度：前5大占比 55.15% < 60%，不会命中")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
