"""
规则 8：低毛利/负毛利  LOW_GROSS_MARGIN
PROJECT_CONTEXT.md §5 规则 8

判断逻辑
  按 transaction_id 聚合资金流：
    margin_pct = (sum_receive - sum_pay) / sum_receive * 100
  当 margin_pct < 阈值 时命中（负毛利自然也命中）。
  仅统计有收款（sum_receive > 0）的交易；无收款时毛利率无定义，不判定。

阈值
  threshold_json.gross_margin_pct（默认 0.6，单位 %，集团统一口径，可配置）

降级说明
  PROJECT_CONTEXT.md §5 原口径读 transaction_master.gross_margin_pct，
  该聚合表（aggregate_service）尚未实现（阶段 3 遗留 S3）；
  本实现按时点数据从 payment 现算，口径与文档公式一致，后续接入聚合表只需换数据源。

风险等级：MEDIUM（最终取值以 rule_def 为准）

证据字段
  payment.amount（逐笔收付）、聚合值 gross_margin_pct / receive_sum / pay_sum

测试用例（tests/test_detection.py）
  TX-R8  付款 99950 / 收款 100000 → 毛利率 0.05% < 0.6% → 命中 1 条
  TX-OK  仅收款 10000（无付款）→ 毛利率 100% → 不命中
"""
from app.rules.evidence import ev


def check_low_gross_margin(context) -> list[dict]:
    """低毛利/负毛利 → 命中列表"""
    hits: list[dict] = []

    threshold = context.rule_threshold(8)
    try:
        min_pct = float(threshold.get("gross_margin_pct", 0.6))
    except (TypeError, ValueError):
        min_pct = 0.6

    receive_sum: dict[str, float] = {}
    pay_sum: dict[str, float] = {}
    rows_by_txn: dict[str, list] = {}

    for p in context.payments():
        if not p.transaction_id:
            continue
        amt = float(p.amount or 0)
        if p.direction == "receive":
            receive_sum[p.transaction_id] = receive_sum.get(p.transaction_id, 0.0) + amt
        elif p.direction == "pay":
            pay_sum[p.transaction_id] = pay_sum.get(p.transaction_id, 0.0) + amt
        else:
            continue
        rows_by_txn.setdefault(p.transaction_id, []).append(p)

    for txid, total_receive in receive_sum.items():
        if total_receive <= 0:
            continue  # 无收款 → 毛利率无定义
        total_pay = pay_sum.get(txid, 0.0)
        margin_pct = round((total_receive - total_pay) / total_receive * 100, 4)
        if margin_pct >= min_pct:
            continue

        evidence = [
            ev("payment", p.id, p.payment_no, "amount",
               p.amount, False,
               f"{'收款' if p.direction == 'receive' else '付款'}记录")
            for p in rows_by_txn.get(txid, [])
        ]
        evidence.append(
            ev("payment", 0, None, "gross_margin_pct", margin_pct, True,
               f"收款合计 {total_receive} - 付款合计 {total_pay}，"
               f"毛利率 {margin_pct}% 低于阈值 {min_pct}%")
        )

        hits.append({
            "transaction_id": txid,
            "summary": (
                f"交易 {txid} 毛利率 {margin_pct}%（收款 {total_receive} / 付款 {total_pay}），"
                f"低于阈值 {min_pct}%"
            ),
            "evidence": evidence,
            "risk_level": "MEDIUM",
            "suggestion": "核实低毛利原因；是否为走量业务、融资性贸易、或亏损转移",
        })

    return hits
