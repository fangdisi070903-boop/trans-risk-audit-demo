#!/usr/bin/env python3
"""
backend/scripts/gen_test_data.py
================================
生成 10 笔交易的测试 CSV（合同 / 报关 / 资金 / 发票 / 审批 共 5 个文件）。

数据设计
  - 7 笔正常交易：合同 → 报关 → 开票 → 收款，金额一致、日期顺序正常
  - 3 笔故意异常：
      1) TX-TEST-0008  有合同但没付款（也无报关/发票）→ 规则01 有合同无执行
      2) TX-TEST-0009  合同签订日期晚于报关日期        → 规则02 合同晚于报关
      3) TX-TEST-0010  实收 165000 超过发票 132000     → 规则06 实收超过发票金额

  金额刻意控制在同一量级（16.5万~21万），使「客户集中度」前五名占比约 53%，
  避免 10 笔小样本下规则10 被正常数据误触发。

  CSV 表头直接使用数据库字段名（contract / declaration / payment / invoice / approval_record），
  导入模块 HEADER_ALIASES 同时支持这些英文名。

用法
  cd backend && python3 scripts/gen_test_data.py
  默认输出目录：backend/data/test_data_10/
"""
import csv
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "test_data_10"

# 10 笔交易主数据（编号统一按序号生成，避免手写错位）
# mode: normal | contract_only（有合同无付款）| contract_after_decl（合同晚于报关）| amount_mismatch（金额差异）
TRANSACTIONS = [
    dict(mode="normal", customer="三栄商事株式会社", customer_country="日本",
         supplier="江苏恒瑞新材料有限公司", supplier_country="中国",
         amount=210000.00, product="精密轴承套件 Precision Bearing Kit",
         contract_date="2025-01-06", customs_date="2025-01-16",
         payment_date="2025-02-05", invoice_date="2025-01-20",
         approval_date="2025-01-08", approver="王立群"),
    dict(mode="normal", customer="苏州精工机械有限公司", customer_country="中国",
         supplier="Bavaria Präzision GmbH", supplier_country="德国",
         amount=205000.00, product="数控机床主轴 CNC Spindle Unit",
         contract_date="2025-02-10", customs_date="2025-02-20",
         payment_date="2025-03-14", invoice_date="2025-02-24",
         approval_date="2025-02-12", approver="李静"),
    dict(mode="normal", customer="Nordwind Maschinenbau AG", customer_country="德国",
         supplier="宁波海天精密部件有限公司", supplier_country="中国",
         amount=200000.00, product="液压泵总成 Hydraulic Pump Assembly",
         contract_date="2025-03-03", customs_date="2025-03-13",
         payment_date="2025-04-12", invoice_date="2025-03-17",
         approval_date="2025-03-05", approver="张伟"),
    dict(mode="normal", customer="Pacific Rim Metals Pte Ltd", customer_country="新加坡",
         supplier="无锡华光电子科技有限公司", supplier_country="中国",
         amount=195000.00, product="工业传感器 Industrial Sensors",
         contract_date="2025-04-07", customs_date="2025-04-18",
         payment_date="2025-05-20", invoice_date="2025-04-22",
         approval_date="2025-04-09", approver="陈晨"),
    dict(mode="normal", customer="Gulf Horizon FZE", customer_country="阿联酋",
         supplier="东莞市锐达精密五金有限公司", supplier_country="中国",
         amount=190000.00, product="精密紧固件 Precision Fasteners",
         contract_date="2025-05-06", customs_date="2025-05-19",
         payment_date="2025-06-16", invoice_date="2025-05-23",
         approval_date="2025-05-08", approver="赵敏"),
    dict(mode="normal", customer="Orchard Global Pte Ltd", customer_country="新加坡",
         supplier="台州恒力机电有限公司", supplier_country="中国",
         amount=185000.00, product="电机定转子 Motor Stator & Rotor",
         contract_date="2025-06-02", customs_date="2025-06-12",
         payment_date="2025-07-11", invoice_date="2025-06-16",
         approval_date="2025-06-04", approver="周涛"),
    dict(mode="normal", customer="Van Dijk Trading B.V.", customer_country="荷兰",
         supplier="青岛远洋化工有限公司", supplier_country="中国",
         amount=180000.00, product="工业润滑油 Industrial Lubricant",
         contract_date="2025-07-01", customs_date="2025-07-11",
         payment_date="2025-08-08", invoice_date="2025-07-15",
         approval_date="2025-07-03", approver="吴磊"),
    # 异常 1：合同已批准，但无报关、无收款、无发票（rule 1 只检查这三流）
    dict(mode="contract_only", customer="Rheinland Technik GmbH", customer_country="德国",
         supplier="常州鼎盛精工有限公司", supplier_country="中国",
         amount=175000.00, product="伺服驱动器 Servo Driver",
         contract_date="2025-08-04", approval_date="2025-08-06", approver="孙倩"),
    # 异常 2：合同日期晚于报关放行日期 15 天（倒签）
    dict(mode="contract_after_decl", customer="Kyoto Seiko Co., Ltd.", customer_country="日本",
         supplier="深圳市联创精密模具有限公司", supplier_country="中国",
         amount=170000.00, product="精密模具 Precision Mould",
         contract_date="2025-09-25", customs_date="2025-09-10",
         payment_date="2025-10-15", invoice_date="2025-09-15",
         approval_date="2025-09-26", approver="郑楠"),
    # 异常 3：实收 165000，发票合计仅 132000（差额 33000，触发 rule 6）
    dict(mode="amount_mismatch", customer="Maple Ridge Trading Inc.", customer_country="加拿大",
         supplier="佛山市顺德区金鹏家电有限公司", supplier_country="中国",
         amount=165000.00, product="商用咖啡机 Commercial Coffee Machine",
         contract_date="2025-10-06", customs_date="2025-10-16",
         payment_date="2025-11-05", invoice_date="2025-10-20",
         approval_date="2025-10-08", approver="黄璐",
         invoice_total=132000.00),
]

CONTRACT_HEADER = ["contract_no", "transaction_id", "contract_date", "customer_name",
                   "customer_country", "supplier_name", "supplier_country", "amount",
                   "currency", "product_desc", "approval_status"]
CUSTOMS_HEADER = ["declaration_no", "transaction_id", "contract_no", "customs_date",
                  "trade_country", "customs_currency", "declaration_amount", "direction"]
PAYMENT_HEADER = ["transaction_id", "contract_no", "payment_no", "payment_date", "direction",
                  "payer_name", "payee_name", "amount", "currency", "payment_method"]
INVOICE_HEADER = ["invoice_no", "transaction_id", "issue_date", "issuer_name",
                  "receiver_name", "amount", "tax_amount", "total_amount"]
APPROVAL_HEADER = ["transaction_id", "contract_no", "approval_type", "approver",
                   "approve_date", "decision", "remark"]


def _write(path: Path, header: list[str], rows: list[list]) -> None:
    # utf-8-sig：Excel 双击打开不乱码，导入模块也优先按 utf-8-sig 解码
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def build_rows() -> dict[str, list[list]]:
    contracts, customs, payments, invoices, approvals = [], [], [], [], []

    for idx, t in enumerate(TRANSACTIONS, 1):
        tx = f"TX-TEST-{idx:04d}"
        contract_no = f"CT-TEST-{idx:04d}"
        decl_no = f"DEC-TEST-{idx:04d}"
        pay_no = f"PAY-TEST-{idx:04d}"
        inv_no = f"INV-TEST-{idx:04d}"

        contracts.append([
            contract_no, tx, t["contract_date"], t["customer"], t["customer_country"],
            t["supplier"], t["supplier_country"], f"{t['amount']:.2f}", "USD",
            t["product"], "approved",
        ])

        approvals.append([
            tx, contract_no, "合同审批", t["approver"], t["approval_date"],
            "approve", "测试数据",
        ])

        if t["mode"] == "contract_only":
            continue  # 无报关 / 无收款 / 无发票

        declared = t.get("declared_amount", t["amount"])
        customs.append([
            decl_no, tx, contract_no, t["customs_date"], t["customer_country"],
            "USD", f"{declared:.2f}", "export",
        ])

        payments.append([
            tx, contract_no, pay_no, t["payment_date"], "receive",
            t["customer"], t["supplier"], f"{t['amount']:.2f}", "USD", "T/T",
        ])

        total = t.get("invoice_total", t["amount"])
        net = round(total / 1.13, 2)
        invoices.append([
            inv_no, tx, t["invoice_date"], t["supplier"], t["customer"],
            f"{net:.2f}", f"{round(total - net, 2):.2f}", f"{total:.2f}",
        ])

    return {
        "contract.csv": contracts,
        "customs.csv": customs,
        "payment.csv": payments,
        "invoice.csv": invoices,
        "approval.csv": approvals,
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = build_rows()
    headers = {
        "contract.csv": CONTRACT_HEADER,
        "customs.csv": CUSTOMS_HEADER,
        "payment.csv": PAYMENT_HEADER,
        "invoice.csv": INVOICE_HEADER,
        "approval.csv": APPROVAL_HEADER,
    }
    for name, data in rows.items():
        _write(OUT_DIR / name, headers[name], data)
        print(f"  {name:<13} {len(data):>2} 行")

    print(f"\n输出目录：{OUT_DIR}")
    print("\n埋点说明：")
    print("  TX-TEST-0008  有合同但没付款（无报关/无收款/无发票）→ 规则01 有合同无执行")
    print("  TX-TEST-0009  合同签订 2025-09-25 晚于报关 2025-09-10 → 规则02 合同晚于报关")
    print("  TX-TEST-0010  实收 165000.00 vs 发票合计 132000.00      → 规则06 实收超过发票金额")
    print("\n导入顺序：contract → customs → payment → invoice → approval")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
