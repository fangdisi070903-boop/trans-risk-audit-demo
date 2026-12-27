"""
规则 6：实收超过发票金额  RECEIVE_OVER_INVOICE
PROJECT_CONTEXT.md §5 规则 6

判断逻辑：同一 transaction_id 下
         sum(payment where direction='receive') > sum(invoice.total_amount) + min_diff
阈值：threshold_json.min_diff（默认 0.01）
风险等级：MEDIUM（最终取值以 rule_def 为准）
"""
from app.rules.evidence import ev


def check_receive_over_invoice(context) -> list[dict]:
    """实收超过发票金额 → 命中列表"""
    hits: list[dict] = []

    threshold = context.rule_threshold(6)
    try:
        min_diff = float(threshold.get("min_diff", 0.01))
    except (TypeError, ValueError):
        min_diff = 0.01

    # 按 transaction_id 聚合：收款合计 vs 发票合计
    receive_sum: dict[str, float] = {}
    receive_rows: dict[str, list] = {}
    for p in context.payments():
        if p.direction != "receive" or not p.transaction_id:
            continue
        amt = float(p.amount or 0)
        receive_sum[p.transaction_id] = receive_sum.get(p.transaction_id, 0.0) + amt
        receive_rows.setdefault(p.transaction_id, []).append(p)

    invoice_sum: dict[str, float] = {}
    invoice_rows: dict[str, list] = {}
    for i in context.invoices():
        if not i.transaction_id:
            continue
        amt = float(i.total_amount or 0)
        invoice_sum[i.transaction_id] = invoice_sum.get(i.transaction_id, 0.0) + amt
        invoice_rows.setdefault(i.transaction_id, []).append(i)

    for txid, total_receive in receive_sum.items():
        total_invoice = invoice_sum.get(txid, 0.0)
        if txid not in invoice_sum:
            # 该交易完全没有发票记录 → 无"发票金额"可比对，本规则不判定
            # （"有收款无发票"属于另一类问题，避免与此处重叠误报）
            continue
        diff = round(total_receive - total_invoice, 2)
        if diff <= min_diff:
            continue

        evidence = [
            ev("payment", p.id, p.payment_no, "amount",
               p.amount, False, "收款记录")
            for p in receive_rows.get(txid, [])
        ]
        evidence += [
            ev("invoice", i.id, i.invoice_no, "total_amount",
               i.total_amount, False, "发票金额")
            for i in invoice_rows.get(txid, [])
        ]
        evidence.append(
            ev("invoice", 0, None, "diff_amount", diff, True,
               f"实收合计 {total_receive} 超过发票合计 {total_invoice}，差额 {diff}")
        )

        hits.append({
            "transaction_id": txid,
            "summary": (
                f"交易 {txid} 实收 {total_receive} 超过发票合计 {total_invoice}，"
                f"差额 {diff}"
            ),
            "evidence": evidence,
            "risk_level": "MEDIUM",
            "suggestion": "核实是否存在未开票收入；多收部分是否需退还或转入营业外",
        })

    return hits
