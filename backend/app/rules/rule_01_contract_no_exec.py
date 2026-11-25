"""
规则 1：有合同无执行  CONTRACT_NO_EXEC
PROJECT_CONTEXT.md §5 规则 1

判断逻辑：合同已批准（approval_status='approved'），且报关 / 付款 / 发票三者全无。
关联口径：contract_no 与 transaction_id 双向匹配（任一命中即视为"有执行"）。
风险等级：MEDIUM（最终取值以 rule_def 为准）
"""
from app.rules.evidence import ev


def check_contract_no_exec(context) -> list[dict]:
    """有合同无执行 → 命中列表"""
    hits: list[dict] = []

    # 三流的关联键集合（contract_no / transaction_id 任一命中即算"有"）
    def _keys(stream: str) -> set[str]:
        keys: set[str] = set()
        for row in getattr(context, stream)():
            for attr in ("contract_no", "transaction_id"):
                v = getattr(row, attr, None)
                if v:
                    keys.add(v)
        return keys

    decl_keys = _keys("declarations")
    pay_keys = _keys("payments")
    inv_keys = _keys("invoices")

    for c in context.contracts():
        if c.approval_status != "approved":
            continue

        own_keys = {k for k in (c.contract_no, c.transaction_id) if k}
        if own_keys & decl_keys or own_keys & pay_keys or own_keys & inv_keys:
            continue  # 有任意执行痕迹，不算"无执行"

        txid = c.transaction_id or f"TX-{c.contract_no}"
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"合同 {c.contract_no}（客户 {c.customer_name} / 金额 {c.amount} "
                f"{c.currency}）已批准但无报关、付款、发票记录"
            ),
            "evidence": [
                ev("contract", c.id, c.contract_no, "approval_status",
                   c.approval_status, False, "合同已批准"),
                ev("contract", c.id, c.contract_no, "contract_date",
                   c.contract_date, False, "合同签订日期"),
                ev("declaration", 0, None, "id", None, True, "无关联报关单"),
                ev("payment", 0, None, "id", None, True, "无关联收付款记录"),
                ev("invoice", 0, None, "id", None, True, "无关联发票"),
            ],
            "risk_level": "MEDIUM",
            "suggestion": (
                "核实合同是否已实际执行；若未执行，走终止流程；"
                "若已执行但未录入，补录数据"
            ),
        })

    return hits
