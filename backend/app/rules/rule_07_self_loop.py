"""
规则 7：自循环交易  SELF_LOOP
PROJECT_CONTEXT.md §5 规则 7

判断逻辑（两个口径取并集，避免漏检）
  口径 A：合同客户 = 合同供应商（customer_name == supplier_name）
  口径 B：同一 transaction_id 下存在双向闭环资金
          p1.payer_name == p2.payee_name 且 p1.payee_name == p2.payer_name（A→B 且 B→A）

阈值
  threshold_json.run_payment_loop（默认 True）
    - True  ：口径 A + 口径 B 都执行
    - False ：只执行口径 A（部分企业代收代付频繁，可关闭口径 B 降噪）

风险等级：HIGH（最终取值以 rule_def 为准）

证据字段
  口径 A：contract.customer_name / contract.supplier_name
  口径 B：payment.payer_name / payment.payee_name / payment.amount（双向各 1 笔）

测试用例（tests/test_detection.py）
  HT-R7  客户 = 供应商 = 「循环主体」          → 口径 A 命中 1 条
  TX-R7B 主体X→主体Y 1000 + 主体Y→主体X 1010 → 口径 B 命中 1 条
"""
from app.rules.evidence import ev


def _check_contract_loop(context) -> list[dict]:
    """口径 A：合同客户与供应商为同一主体。"""
    hits: list[dict] = []

    for c in context.contracts():
        customer = (c.customer_name or "").strip()
        supplier = (c.supplier_name or "").strip()
        if not customer or customer != supplier:
            continue

        txid = c.transaction_id or f"TX-{c.contract_no}"
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"合同 {c.contract_no} 的客户与供应商均为「{customer}」（交易 {txid}），"
                f"存在自循环交易特征"
            ),
            "evidence": [
                ev("contract", c.id, c.contract_no, "customer_name",
                   c.customer_name, True, "合同客户与供应商为同一主体"),
                ev("contract", c.id, c.contract_no, "supplier_name",
                   c.supplier_name, True, "合同供应商与客户为同一主体"),
                ev("contract", c.id, c.contract_no, "amount",
                   c.amount, False, f"合同金额 {c.amount} {c.currency}"),
            ],
            "risk_level": "HIGH",
            "suggestion": "穿透客户/供应商工商信息，核实是否为关联方；交易是否有真实货物流转",
        })

    return hits


def _check_payment_loop(context) -> list[dict]:
    """口径 B：同一交易存在双向闭环付款（A→B 且 B→A）。"""
    hits: list[dict] = []

    by_txn = context.index("payment", "transaction_id")
    for txid, rows in by_txn.items():
        seen: dict[tuple[str, str], object] = {}
        pair = None
        for p in rows:
            payer = (p.payer_name or "").strip()
            payee = (p.payee_name or "").strip()
            if not payer or not payee or payer == payee:
                continue  # 主体缺失或同名，不构成双向闭环
            if (payee, payer) in seen:
                pair = (seen[(payee, payer)], p)
                break
            seen.setdefault((payer, payee), p)

        if pair is None:
            continue

        p1, p2 = pair
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"交易 {txid} 存在双向闭环资金："
                f"{p1.payer_name}→{p1.payee_name}（{p1.payment_no}，{p1.amount}）与 "
                f"{p2.payer_name}→{p2.payee_name}（{p2.payment_no}，{p2.amount}），"
                f"资金回流至原付款方"
            ),
            "evidence": [
                ev("payment", p1.id, p1.payment_no, "payer_name",
                   p1.payer_name, False, "首笔资金付款方"),
                ev("payment", p1.id, p1.payment_no, "payee_name",
                   p1.payee_name, True, "首笔资金收款方（反向流的付款方）"),
                ev("payment", p1.id, p1.payment_no, "amount",
                   p1.amount, False, "首笔金额"),
                ev("payment", p2.id, p2.payment_no, "payer_name",
                   p2.payer_name, True, "反向资金付款方（与首笔收款方同主体）"),
                ev("payment", p2.id, p2.payment_no, "payee_name",
                   p2.payee_name, False, "反向资金收款方（与首笔付款方同主体）"),
                ev("payment", p2.id, p2.payment_no, "amount",
                   p2.amount, False, "反向金额"),
            ],
            "risk_level": "HIGH",
            "suggestion": "穿透客户/供应商工商信息，核实是否为关联方；交易是否有真实货物流转",
        })

    return hits


def check_self_loop(context) -> list[dict]:
    """自循环交易 → 命中列表（口径 A ∪ 口径 B）"""
    threshold = context.rule_threshold(7)
    run_payment_loop = bool(threshold.get("run_payment_loop", True))

    hits = _check_contract_loop(context)
    if run_payment_loop:
        hits.extend(_check_payment_loop(context))

    return hits
