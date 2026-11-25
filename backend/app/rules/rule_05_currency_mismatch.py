"""
规则 5：付汇与报关币种不一致  CURRENCY_MISMATCH
PROJECT_CONTEXT.md §5 规则 5

判断逻辑：payment.currency != declaration.customs_currency
关联口径：transaction_id 优先，缺失时回退 contract_no。
风险等级：MEDIUM（最终取值以 rule_def 为准）
"""
from app.rules.evidence import ev


def check_currency_mismatch(context) -> list[dict]:
    """付汇与报关币种不一致 → 命中列表"""
    hits: list[dict] = []

    decl_by_txn = context.index("declaration", "transaction_id")
    decl_by_no = context.index("declaration", "contract_no")

    for p in context.payments():
        decls = []
        if p.transaction_id:
            decls.extend(decl_by_txn.get(p.transaction_id, []))
        if p.contract_no:
            decls.extend(decl_by_no.get(p.contract_no, []))

        for d in {x.id: x for x in decls}.values():
            if not p.currency or not d.customs_currency:
                continue
            if p.currency.strip().upper() == d.customs_currency.strip().upper():
                continue

            txid = p.transaction_id or d.transaction_id or f"TX-{d.declaration_no}"
            hits.append({
                "transaction_id": txid,
                "summary": (
                    f"报关单 {d.declaration_no} 币种 {d.customs_currency}，"
                    f"但收付款 {p.payment_no} 币种 {p.currency}"
                    f"（金额 {p.amount} {p.currency}）"
                ),
                "evidence": [
                    ev("declaration", d.id, d.declaration_no, "customs_currency",
                       d.customs_currency, False, "申报币种"),
                    ev("declaration", d.id, d.declaration_no, "declaration_amount",
                       d.declaration_amount, False, "申报金额"),
                    ev("payment", p.id, p.payment_no, "currency",
                       p.currency, True, "收付币种与申报币种不一致"),
                    ev("payment", p.id, p.payment_no, "amount",
                       p.amount, False, "实际收付金额"),
                ],
                "risk_level": "MEDIUM",
                "suggestion": "核实币种换算是否有合同依据；是否存在汇率操纵嫌疑",
            })

    return hits
