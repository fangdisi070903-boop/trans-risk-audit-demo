"""
规则 4：第三方代付  THIRD_PARTY_PAY
PROJECT_CONTEXT.md §5 规则 4

判断逻辑：
  direction='receive' → payment.payer_name  != contract.customer_name
  direction='pay'     → payment.payee_name  != contract.supplier_name
白名单：threshold_json.exclude_counterparty 里的主体名不参与判定（如集团财务中心代收代付）。
风险等级：HIGH（最终取值以 rule_def 为准）
"""
from app.rules.evidence import ev


def check_third_party_pay(context) -> list[dict]:
    """第三方代付 → 命中列表"""
    hits: list[dict] = []

    threshold = context.rule_threshold(4)
    exclude = {str(x).strip() for x in (threshold.get("exclude_counterparty") or []) if str(x).strip()}

    by_no = context.index("contract", "contract_no")
    by_txn = context.index("contract", "transaction_id")

    for p in context.payments():
        contract = None
        if p.contract_no and by_no.get(p.contract_no):
            contract = by_no[p.contract_no][0]
        elif p.transaction_id and by_txn.get(p.transaction_id):
            contract = by_txn[p.transaction_id][0]

        if contract is None:
            continue  # 没有合同做对手方基准，本规则不判定

        if p.direction == "receive":
            expected, actual, field = contract.customer_name, p.payer_name, "payer_name"
        elif p.direction == "pay":
            expected, actual, field = contract.supplier_name, p.payee_name, "payee_name"
        else:
            continue

        if actual == expected:
            continue
        if actual in exclude or expected in exclude:
            continue

        txid = p.transaction_id or contract.transaction_id or f"TX-{contract.contract_no}"
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"合同 {contract.contract_no} 约定对手方为 {expected}，"
                f"但实际{'收款' if p.direction == 'receive' else '付款'}方为 {actual}"
                f"（{p.payment_no}，金额 {p.amount} {p.currency}）"
            ),
            "evidence": [
                ev("contract", contract.id, contract.contract_no, "customer_name",
                   contract.customer_name, False, "合同客户（应收款方）"),
                ev("contract", contract.id, contract.contract_no, "supplier_name",
                   contract.supplier_name, False, "合同供应商（应付款方）"),
                ev("payment", p.id, p.payment_no, field, actual, True,
                   f"实际资金对手方与合同不一致（应为 {expected}）"),
                ev("payment", p.id, p.payment_no, "amount",
                   p.amount, False, "实际收付金额"),
            ],
            "risk_level": "HIGH",
            "suggestion": "要求提供代付协议或三方协议；核实资金最终流向",
        })

    return hits
