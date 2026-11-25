"""
规则 3：有报关无付款  DECL_NO_PAYMENT
PROJECT_CONTEXT.md §5 规则 3

判断逻辑：报关存在，但「与报关方向匹配」的收付款记录不存在。
         export → 应存在 receive；import → 应存在 pay。
关联口径：transaction_id 优先，缺失时回退 contract_no。
风险等级：MEDIUM（最终取值以 rule_def 为准）
"""
from app.rules.evidence import ev


# 报关方向 → 期望的收付方向
EXPECT_DIRECTION = {"export": "receive", "import": "pay"}
DIRECTION_LABEL = {"export": "出口", "import": "进口"}
PAY_LABEL = {"receive": "收款", "pay": "付款"}


def check_decl_no_payment(context) -> list[dict]:
    """有报关无付款 → 命中列表"""
    hits: list[dict] = []

    pay_by_txn = context.index("payment", "transaction_id")
    pay_by_no = context.index("payment", "contract_no")

    for d in context.declarations():
        expect = EXPECT_DIRECTION.get(d.direction)
        if expect is None:
            continue  # direction 缺失或非法，跳过（数据库 CHECK 已兜底）

        candidates = []
        if d.transaction_id:
            candidates.extend(pay_by_txn.get(d.transaction_id, []))
        if d.contract_no:
            candidates.extend(pay_by_no.get(d.contract_no, []))
        # 去重（同一 payment 可能两条路都命中）
        payments = {p.id: p for p in candidates}.values()

        if any(p.direction == expect for p in payments):
            continue

        txid = d.transaction_id or d.contract_no or f"TX-{d.declaration_no}"
        label = f"{DIRECTION_LABEL.get(d.direction, d.direction)}{PAY_LABEL[expect]}"
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"报关单 {d.declaration_no}（{DIRECTION_LABEL.get(d.direction, d.direction)}，"
                f"金额 {d.declaration_amount} {d.customs_currency}）无匹配的{label}记录"
            ),
            "evidence": [
                ev("declaration", d.id, d.declaration_no, "customs_date",
                   d.customs_date, False, "报关放行日期"),
                ev("declaration", d.id, d.declaration_no, "direction",
                   d.direction, False, f"报关方向 {DIRECTION_LABEL.get(d.direction, d.direction)}"),
                ev("declaration", d.id, d.declaration_no, "declaration_amount",
                   d.declaration_amount, False, "申报金额"),
                ev("payment", 0, None, "direction", expect, True,
                   f"无 {expect}（{PAY_LABEL[expect]}）方向记录"),
            ],
            "risk_level": "MEDIUM",
            "suggestion": "核实结算安排；是否存在长期挂账未清的应收/应付",
        })

    return hits
