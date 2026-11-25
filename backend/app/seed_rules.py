"""
backend/app/seed_rules.py
========================
12 条 rule_def 种子。用 ORM 写最稳，不会有 SQL 引号/参数/换行问题。
在 FastAPI lifespan 里 create_all **之后** 调用。
"""
from app.models.rule_def import RuleDef


# 严格对齐 PROJECT_CONTEXT.md §5 规则定义
SEED_ROWS = [
    dict(id=1,  rule_code='CONTRACT_NO_EXEC',       rule_name='有合同无执行',
         category='DOC_CHECK',   risk_level='MEDIUM', threshold_json={},
         enabled=True,
         description='合同已批准但无出运与收付记录',
         handler_class='rules.rule_01_contract_no_exec.ContractNoExecHandler',
         suggestion='核实合同是否已实际执行；若未执行，走终止流程；若已执行但未录入，补录数据'),
    dict(id=2,  rule_code='CONTRACT_AFTER_DECL',    rule_name='合同晚于报关',
         category='TIME_CHECK',  risk_level='HIGH',   threshold_json={},
         enabled=True,
         description='合同签订日期晚于海关放行日期（倒签）',
         handler_class='rules.rule_02_contract_after_decl.ContractAfterDeclHandler',
         suggestion='核实合同倒签原因；是否存在未签合同先操作的内控缺失'),
    dict(id=3,  rule_code='DECL_NO_PAYMENT',        rule_name='有报关无付款',
         category='DOC_CHECK',   risk_level='MEDIUM', threshold_json={},
         enabled=True,
         description='货物已出运而款项长期未收付',
         handler_class='rules.rule_03_decl_no_payment.DeclNoPaymentHandler',
         suggestion='核实结算安排；是否存在长期挂账未清的应收/应付'),
    dict(id=4,  rule_code='THIRD_PARTY_PAY',        rule_name='第三方代付',
         category='DOC_CHECK',   risk_level='HIGH',   threshold_json={'exclude_counterparty': []},
         enabled=True,
         description='实际付款人与合同对手方不一致',
         handler_class='rules.rule_04_third_party_pay.ThirdPartyPayHandler',
         suggestion='要求提供代付协议或三方协议；核实资金最终流向'),
    dict(id=5,  rule_code='CURRENCY_MISMATCH',      rule_name='付汇与报关币种不一致',
         category='DOC_CHECK',   risk_level='MEDIUM', threshold_json={},
         enabled=True,
         description='结算币种与申报币种不一致',
         handler_class='rules.rule_05_currency_mismatch.CurrencyMismatchHandler',
         suggestion='核实币种换算是否有合同依据；是否存在汇率操纵嫌疑'),
    dict(id=6,  rule_code='RECEIVE_OVER_INVOICE',   rule_name='实收超过发票金额',
         category='DOC_CHECK',   risk_level='MEDIUM', threshold_json={'min_diff': 0.01},
         enabled=True,
         description='多收款项长期未核对清理',
         handler_class='rules.rule_06_receive_over_invoice.ReceiveOverInvoiceHandler',
         suggestion='核实是否存在未开票收入；多收部分是否需退还或转入营业外'),
    dict(id=7,  rule_code='SELF_LOOP',              rule_name='自循环交易',
         category='LOOP_CHECK',  risk_level='HIGH',   threshold_json={'run_payment_loop': True},
         enabled=True,
         description='客户与供应商为同一主体/双向闭环资金',
         handler_class='rules.rule_07_self_loop.SelfLoopHandler',
         suggestion='穿透客户/供应商工商信息，核实是否为关联方；交易是否有真实货物流转'),
    dict(id=8,  rule_code='LOW_GROSS_MARGIN',       rule_name='低毛利/负毛利',
         category='PROFIT',      risk_level='MEDIUM', threshold_json={'gross_margin_pct': 0.6},
         enabled=True,
         description='毛利率低于 0.6%',
         handler_class='rules.rule_08_low_gross_margin.LowGrossMarginHandler',
         suggestion='核实低毛利原因；是否为走量业务、融资性贸易、或亏损转移'),
    dict(id=9,  rule_code='PAY_GAP_ABNORMAL',       rule_name='收付间隔异常',
         category='TIME_CHECK',  risk_level='MEDIUM', threshold_json={'min_gap_days': 7, 'max_gap_days': 180},
         enabled=True,
         description='收付间隔<7天（快进快出）或>180天（长期占用）',
         handler_class='rules.rule_09_pay_gap.PayGapHandler',
         suggestion='快进快出核实是否无真实货物流转；长期占用核实资金占用的商业合理性'),
    dict(id=10, rule_code='CUSTOMER_CONCENTRATION', rule_name='客户集中度 > 60%',
         category='COUNTERPARTY', risk_level='MEDIUM', threshold_json={'top_n': 5, 'threshold_pct': 60},
         enabled=True,
         description='前五大客户收入占比超过 60%',
         handler_class='rules.rule_10_customer_concentration.CustomerConcentrationHandler',
         suggestion='评估单一客户依赖风险；是否存在配合型交易'),
    dict(id=11, rule_code='ENTREPOT_NO_MOVEMENT',   rule_name='转口货物无真实位移',
         category='LOOP_CHECK',  risk_level='HIGH',   threshold_json={'same_port': True},
         enabled=True,
         description='购销两端同港交货、货物未发生实际位移',
         handler_class='rules.rule_11_entrepot_no_movement.EntrepotNoMovementHandler',
         suggestion='核实转口交易的仓储/加工环节证据；是否存在纸面转口'),
    dict(id=12, rule_code='TRACE_MISSING',          rule_name='决策审批与系统留痕缺失',
         category='TRACE',       risk_level='MEDIUM', threshold_json={},
         enabled=True,
         description='关键决策无审批记录，或业务在系统外操作',
         handler_class='rules.rule_12_trace_missing.TraceMissingHandler',
         suggestion='核实审批是否通过线下执行；若是，补录并评估内控漏洞'),
]


def seed_rule_def(db_session, force_reset=False):
    """
    灌 12 条规则种子。

    - 默认 **幂等 + 非破坏**：只补插库里缺失的 id，已有规则（含用户改过的
      threshold_json / enabled）原样保留，重启不会被重置。
    - force_reset=True：先清空再重灌（仅初始化脚本 --force 场景使用）。

    返回本次实际插入的条数。
    """
    if force_reset:
        db_session.query(RuleDef).delete()
        db_session.commit()

    existing_ids = {row[0] for row in db_session.query(RuleDef.id).all()}
    missing = [r for r in SEED_ROWS if r["id"] not in existing_ids]

    if missing:
        db_session.bulk_insert_mappings(RuleDef, missing)
        db_session.commit()

    return len(missing)
