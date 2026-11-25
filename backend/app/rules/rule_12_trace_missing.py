"""
规则 12：决策审批与系统留痕缺失  TRACE_MISSING
PROJECT_CONTEXT.md §5 规则 12

判断逻辑
  对 approval_status='approved' 的合同：
    1) 按 contract_no 找 approval_type='合同审批' 的审批记录（缺失时回退 transaction_id）
    2) 无任何「合同审批」记录            → 命中（整条留痕缺失）
    3) 有记录但 approve_date 全部为 NULL → 命中（审批日期留痕缺失）
  只要存在 1 条带审批日期的记录即视为留痕完整。

阈值
  无（存在性判定）。

降级说明
  PROJECT_CONTEXT.md §5 还要求「付款记录无付款审批」，但当前 approval_record
  没有可靠的 payment_no / approval_type 规范约定（阶段 3 遗留 S1 关联），
  本阶段仅实现合同分支；待付款审批数据规范落地后在本函数内补第二条分支。

风险等级：MEDIUM（最终取值以 rule_def 为准）

证据字段
  contract.approval_status / contract.contract_no
  approval_record.approval_type / approver / approve_date

测试用例（tests/test_detection.py）
  HT-R12  已批准但无任何审批记录         → 命中 1 条
  HT-R12N 审批记录存在但 approve_date=NULL → 命中 1 条
  HT-R1~R6 / HT-OK 均有合同审批记录       → 不命中
"""
from app.rules.evidence import ev


CONTRACT_APPROVAL = "合同审批"


def _contract_approvals(context, c) -> list:
    """取该合同的「合同审批」记录：contract_no 优先，缺失时回退 transaction_id。"""
    by_no = context.index("approval", "contract_no")
    by_txn = context.index("approval", "transaction_id")

    records = [
        r for r in by_no.get(c.contract_no, [])
        if (r.approval_type or "").strip() == CONTRACT_APPROVAL
    ]
    if not records and c.transaction_id:
        records = [
            r for r in by_txn.get(c.transaction_id, [])
            if (r.approval_type or "").strip() == CONTRACT_APPROVAL
        ]
    return records


def check_trace_missing(context) -> list[dict]:
    """决策审批与系统留痕缺失 → 命中列表（合同分支）"""
    hits: list[dict] = []

    for c in context.contracts():
        if (c.approval_status or "").strip() != "approved":
            continue

        records = _contract_approvals(context, c)
        if any(r.approve_date is not None for r in records):
            continue  # 有带日期的合同审批记录 → 留痕完整

        txid = c.transaction_id or f"TX-{c.contract_no}"
        if not records:
            summary = (
                f"合同 {c.contract_no} 标记为已批准，但系统内无「{CONTRACT_APPROVAL}」记录，"
                f"审批人与审批日期等留痕缺失"
            )
            evidence = [
                ev("contract", c.id, c.contract_no, "approval_status",
                   c.approval_status, True, "合同标记为已批准"),
                ev("approval", 0, None, "id", None, True,
                   f"无「{CONTRACT_APPROVAL}」类型的审批记录"),
            ]
        else:
            summary = (
                f"合同 {c.contract_no} 标记为已批准，"
                f"但审批记录缺少审批日期（approve_date 为空）"
            )
            evidence = [
                ev("contract", c.id, c.contract_no, "approval_status",
                   c.approval_status, True, "合同标记为已批准"),
            ] + [
                item
                for r in records
                for item in (
                    ev("approval", r.id, c.contract_no, "approver",
                       r.approver, False, "审批人（记录存在）"),
                    ev("approval", r.id, c.contract_no, "approve_date",
                       r.approve_date, True, "审批日期为空"),
                )
            ]

        hits.append({
            "transaction_id": txid,
            "summary": summary,
            "evidence": evidence,
            "risk_level": "MEDIUM",
            "suggestion": "核实审批是否通过线下执行；若是，补录并评估内控漏洞",
        })

    return hits
