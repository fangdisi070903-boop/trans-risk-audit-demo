"""
规则 10：客户集中度 > 60%  CUSTOMER_CONCENTRATION
PROJECT_CONTEXT.md §5 规则 10

判断逻辑
  1) 按 contract.customer_name 聚合合同金额，得到各客户收入
  2) 按收入降序取前 top_n 名，计算占比：
       top_ratio = sum(前 top_n 名收入) / sum(全部收入) * 100
  3) top_ratio > threshold_pct 时命中
  命中粒度：参与前 top_n 名的每个客户各产出 1 条（便于逐客户核实），
            transaction_id 取该客户金额最大合同的交易号。

阈值
  threshold_json.top_n（默认 5，前五大客户）
  threshold_json.threshold_pct（默认 60，单位 %，可配置）

降级说明
  PROJECT_CONTEXT.md §5 原口径读 transaction_master.customer / total_amount，
  该聚合表尚未实现（阶段 3 遗留 S3）；本实现直接按 contract.amount 聚合，
  后续接入聚合表只需替换数据源，判断公式不变。

风险等级：MEDIUM（最终取值以 rule_def 为准）

证据字段
  contract.customer_name / contract.amount（该客户最大合同）
  聚合值 customer_revenue（该客户金额合计）、topN_ratio（前 N 名合计占比）

测试用例（tests/test_detection.py）
  数据集含「巨头客户」2000000，前五大合计 2500000 / 全部 2760000 = 90.58% > 60%
  → 前五大客户各命中 1 条，共 5 条
"""
from app.rules.evidence import ev


def check_customer_concentration(context) -> list[dict]:
    """客户集中度 > 阈值 → 命中列表（每个前 N 大客户 1 条）"""
    hits: list[dict] = []

    threshold = context.rule_threshold(10)
    try:
        top_n = int(threshold.get("top_n", 5))
    except (TypeError, ValueError):
        top_n = 5
    try:
        threshold_pct = float(threshold.get("threshold_pct", 60))
    except (TypeError, ValueError):
        threshold_pct = 60
    if top_n <= 0:
        top_n = 5

    revenue: dict[str, float] = {}
    largest_contract: dict[str, object] = {}

    for c in context.contracts():
        name = (c.customer_name or "").strip()
        if not name:
            continue
        amt = float(c.amount or 0)
        revenue[name] = revenue.get(name, 0.0) + amt
        if name not in largest_contract or amt > float(largest_contract[name].amount or 0):
            largest_contract[name] = c

    total = sum(revenue.values())
    if total <= 0:
        return []

    ranked = sorted(revenue.items(), key=lambda kv: (-kv[1], kv[0]))
    top = ranked[:top_n]
    top_sum = sum(amt for _, amt in top)
    ratio = top_sum / total * 100
    if ratio <= threshold_pct:
        return []

    ratio_text = round(ratio, 2)
    top_list = "、".join(f"{name}({round(amt, 2)})" for name, amt in top)

    for name, cust_revenue in top:
        c = largest_contract[name]
        txid = c.transaction_id or f"TX-{c.contract_no}"
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"客户「{name}」合同金额合计 {round(cust_revenue, 2)}，"
                f"前{top_n}大客户收入占比 {ratio_text}%，超过阈值 {threshold_pct}%"
                f"（前{top_n}名：{top_list}）"
            ),
            "evidence": [
                ev("contract", c.id, c.contract_no, "customer_name",
                   c.customer_name, True, "参与高集中度的客户"),
                ev("contract", c.id, c.contract_no, "amount",
                   c.amount, False, "该客户最大单笔合同金额"),
                ev("contract", 0, None, "customer_revenue", round(cust_revenue, 2), True,
                   f"该客户合同金额合计 {round(cust_revenue, 2)}"),
                ev("contract", 0, None, f"top{top_n}_ratio", ratio_text, True,
                   f"前{top_n}大客户收入占比 {ratio_text}%，超过阈值 {threshold_pct}%；"
                   f"前{top_n}名：{top_list}"),
            ],
            "risk_level": "MEDIUM",
            "suggestion": "评估单一客户依赖风险；是否存在配合型交易",
        })

    return hits
