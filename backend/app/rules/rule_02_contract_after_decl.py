"""
规则 2：合同晚于报关  CONTRACT_AFTER_DECL
PROJECT_CONTEXT.md §5 规则 2

判断逻辑：contract.contract_date > declaration.customs_date（倒签）
关联口径：declaration.contract_no 优先，缺失时回退 transaction_id。
风险等级：HIGH（最终取值以 rule_def 为准）
"""
from app.rules.evidence import ev


def check_contract_after_decl(context) -> list[dict]:
    """合同晚于报关 → 命中列表"""
    hits: list[dict] = []

    by_no = context.index("contract", "contract_no")
    by_txn = context.index("contract", "transaction_id")

    for d in context.declarations():
        contract = None
        if d.contract_no and by_no.get(d.contract_no):
            contract = by_no[d.contract_no][0]
        elif d.transaction_id and by_txn.get(d.transaction_id):
            contract = by_txn[d.transaction_id][0]

        if contract is None:
            continue
        if contract.contract_date is None or d.customs_date is None:
            continue
        if contract.contract_date <= d.customs_date:
            continue

        gap_days = (contract.contract_date - d.customs_date).days
        txid = d.transaction_id or contract.transaction_id or f"TX-{contract.contract_no}"
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"合同 {contract.contract_no} 签订于 {contract.contract_date}，"
                f"晚于报关单 {d.declaration_no} 放行日 {d.customs_date}，倒签 {gap_days} 天"
            ),
            "evidence": [
                ev("contract", contract.id, contract.contract_no, "contract_date",
                   contract.contract_date, True, f"合同日期晚于报关日 {gap_days} 天"),
                ev("declaration", d.id, d.declaration_no, "customs_date",
                   d.customs_date, False, "海关放行日期"),
                ev("declaration", d.id, d.declaration_no, "declaration_no",
                   d.declaration_no, False, "报关单号"),
            ],
            "risk_level": "HIGH",
            "suggestion": "核实合同倒签原因；是否存在未签合同先操作的内控缺失",
        })

    return hits
