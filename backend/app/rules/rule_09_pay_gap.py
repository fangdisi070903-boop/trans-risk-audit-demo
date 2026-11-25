"""
规则 9：收付间隔异常  PAY_GAP_ABNORMAL
PROJECT_CONTEXT.md §5 规则 9

判断逻辑
  同一 transaction_id 下取最早 / 最晚 payment_date：
    gap_days = (last_payment_date - first_payment_date).days
  命中条件：gap_days < min_gap_days（快进快出）
            或 gap_days > max_gap_days（长期占用）
  同一交易至少需要 2 笔有效收付记录（单笔无法计算间隔，不判定）。

阈值
  threshold_json.min_gap_days（默认 7 天，快进快出）
  threshold_json.max_gap_days（默认 180 天，长期占用）

风险等级
  gap < min_gap_days → MEDIUM（快进快出）
  gap > max_gap_days → HIGH（长期占用）
  最终落库取值以 rule_def 为准。

证据字段
  payment.payment_date（首笔 / 末笔）、payment.amount、聚合值 gap_days

测试用例（tests/test_detection.py）
  TX-R9A 付款 2025-09-01 / 收款 2025-09-03 → 间隔 2 天 → 命中（快进快出）
  TX-R9B 付款 2025-01-05 / 收款 2025-08-05 → 间隔 212 天 → 命中（长期占用）
  TX-R8  付款 2025-08-01 / 收款 2025-08-10 → 间隔 9 天 → 在 [7,180] 区间，不命中
"""
from app.rules.evidence import ev


def check_pay_gap(context) -> list[dict]:
    """收付间隔异常 → 命中列表"""
    hits: list[dict] = []

    threshold = context.rule_threshold(9)
    try:
        min_gap_days = int(threshold.get("min_gap_days", 7))
    except (TypeError, ValueError):
        min_gap_days = 7
    try:
        max_gap_days = int(threshold.get("max_gap_days", 180))
    except (TypeError, ValueError):
        max_gap_days = 180

    by_txn = context.index("payment", "transaction_id")
    for txid, rows in by_txn.items():
        dated = [p for p in rows if p.payment_date is not None]
        if len(dated) < 2:
            continue  # 单笔收付无法计算间隔

        dated.sort(key=lambda p: (p.payment_date, p.id or 0))
        first, last = dated[0], dated[-1]
        gap_days = (last.payment_date - first.payment_date).days

        if min_gap_days <= gap_days <= max_gap_days:
            continue

        if gap_days < min_gap_days:
            kind, risk = "快进快出", "MEDIUM"
            desc = f"间隔 {gap_days} 天，小于阈值 {min_gap_days} 天（快进快出）"
            suggestion = "快进快出核实是否无真实货物流转；是否存在资金过账/通道业务"
        else:
            kind, risk = "长期占用", "HIGH"
            desc = f"间隔 {gap_days} 天，超过阈值 {max_gap_days} 天（长期占用）"
            suggestion = "长期占用核实资金占用的商业合理性；是否存在变相融资或资金占用"

        hits.append({
            "transaction_id": txid,
            "summary": (
                f"交易 {txid} 首次收付 {first.payment_date} 至末次收付 {last.payment_date}，"
                f"间隔 {gap_days} 天（{kind}）"
            ),
            "evidence": [
                ev("payment", first.id, first.payment_no, "payment_date",
                   first.payment_date, True, f"首次收付日期（{desc}）"),
                ev("payment", first.id, first.payment_no, "amount",
                   first.amount, False,
                   f"首笔{'收款' if first.direction == 'receive' else '付款'}金额"),
                ev("payment", last.id, last.payment_no, "payment_date",
                   last.payment_date, True, "末次收付日期"),
                ev("payment", last.id, last.payment_no, "amount",
                   last.amount, False,
                   f"末笔{'收款' if last.direction == 'receive' else '付款'}金额"),
                ev("payment", 0, None, "gap_days", gap_days, True, desc),
            ],
            "risk_level": risk,
            "suggestion": suggestion,
        })

    return hits
