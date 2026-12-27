"""
规则 11：转口货物无真实位移  ENTREPOT_NO_MOVEMENT
PROJECT_CONTEXT.md §5 规则 11

判断逻辑
  物流单起运港与目的港为同一港口（origin_port == dest_port）→ 货物无实际位移。
  两端港口做 strip 后精确匹配（不做模糊/别名归并，避免误判）。

阈值
  threshold_json.same_port（默认 True）：
    - True ：检测同港物流单
    - False：关闭本规则（不同企业港口命名规范差异大时降噪）

降级说明
  PROJECT_CONTEXT.md §5 原口径仅检测 transaction_master.transaction_type='entrepot'
  的转口交易，该聚合表尚未实现（阶段 3 遗留 S3）；
  本实现对全部物流单执行「同港」判定，命中后再由核查人确认是否转口业务。
  后续接入聚合表时，只需在该函数前加 transaction_type 过滤。

风险等级：HIGH（最终取值以 rule_def 为准）

证据字段
  logistics.origin_port / logistics.dest_port / logistics.ship_date / logistics.shipment_no

测试用例（tests/test_detection.py）
  LOG-R11 起运港 = 目的港 = 「上海港」→ 命中 1 条
  其余物流单起运港 ≠ 目的港 → 不命中
"""
from app.rules.evidence import ev


def check_entrepot_no_movement(context) -> list[dict]:
    """转口货物无真实位移 → 命中列表"""
    hits: list[dict] = []

    threshold = context.rule_threshold(11)
    if not bool(threshold.get("same_port", True)):
        return []

    for l in context.logistics():
        origin = (l.origin_port or "").strip()
        dest = (l.dest_port or "").strip()
        if not origin or not dest or origin != dest:
            continue

        txid = l.transaction_id or f"TX-{l.shipment_no or l.id}"
        hits.append({
            "transaction_id": txid,
            "summary": (
                f"交易 {txid} 的物流单 {l.shipment_no or l.id} 起运港与目的港均为「{origin}」，"
                f"货物未发生真实位移"
            ),
            "evidence": [
                ev("logistics", l.id, l.shipment_no, "origin_port",
                   l.origin_port, True, "起运港"),
                ev("logistics", l.id, l.shipment_no, "dest_port",
                   l.dest_port, True, "目的港与起运港相同，无实际位移"),
                ev("logistics", l.id, l.shipment_no, "ship_date",
                   l.ship_date, False, "出运日期"),
                ev("logistics", l.id, l.shipment_no, "arrival_date",
                   l.arrival_date, False, "到港日期"),
            ],
            "risk_level": "HIGH",
            "suggestion": "核实转口交易的仓储/加工环节证据；是否存在纸面转口",
        })

    return hits
