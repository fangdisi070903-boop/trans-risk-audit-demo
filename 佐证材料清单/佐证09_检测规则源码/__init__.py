"""
app/rules/__init__.py
=====================
规则注册表 —— 检测引擎从这里取「规则编号 → 规则函数」。

约定（PROJECT_CONTEXT.md §6.5）
  - 每条规则一个独立文件：app/rules/rule_{NN}_{snake}.py
  - 模块内统一暴露 `def check_{snake}(context) -> list[dict]`
  - 新增规则只需：写文件 + 在本文件 import + 注册到 `RULE_FUNCTIONS`
"""
from app.rules.rule_01_contract_no_exec import check_contract_no_exec
from app.rules.rule_02_contract_after_decl import check_contract_after_decl
from app.rules.rule_03_decl_no_payment import check_decl_no_payment
from app.rules.rule_04_third_party_pay import check_third_party_pay
from app.rules.rule_05_currency_mismatch import check_currency_mismatch
from app.rules.rule_06_receive_over_invoice import check_receive_over_invoice
from app.rules.rule_07_self_loop import check_self_loop
from app.rules.rule_08_low_gross_margin import check_low_gross_margin
from app.rules.rule_09_pay_gap import check_pay_gap
from app.rules.rule_10_customer_concentration import check_customer_concentration
from app.rules.rule_11_entrepot_no_movement import check_entrepot_no_movement
from app.rules.rule_12_trace_missing import check_trace_missing


# 规则编号（rule_def.id）→ 规则函数
RULE_FUNCTIONS = {
    1: check_contract_no_exec,
    2: check_contract_after_decl,
    3: check_decl_no_payment,
    4: check_third_party_pay,
    5: check_currency_mismatch,
    6: check_receive_over_invoice,
    7: check_self_loop,
    8: check_low_gross_margin,
    9: check_pay_gap,
    10: check_customer_concentration,
    11: check_entrepot_no_movement,
    12: check_trace_missing,
}

# 已实现的规则编号（引擎据此判断"未实现 → 跳过"）
IMPLEMENTED_RULE_IDS = tuple(sorted(RULE_FUNCTIONS))

__all__ = [
    "RULE_FUNCTIONS",
    "IMPLEMENTED_RULE_IDS",
    "check_contract_no_exec",
    "check_contract_after_decl",
    "check_decl_no_payment",
    "check_third_party_pay",
    "check_currency_mismatch",
    "check_receive_over_invoice",
    "check_self_loop",
    "check_low_gross_margin",
    "check_pay_gap",
    "check_customer_concentration",
    "check_entrepot_no_movement",
    "check_trace_missing",
]
