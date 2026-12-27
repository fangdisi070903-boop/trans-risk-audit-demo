"""
app/rules/context.py
====================
检测上下文 DetectionContext —— 规则函数唯一的数据入口。

设计要点（PROJECT_CONTEXT.md §6.5）
  - **懒加载**：每条数据流只在第 1 次访问时查库，未用到的流不会产生 SQL。
  - 日期过滤：按各流「主日期字段」过滤，字段为 NULL 的行**始终保留**（避免漏检）。
  - 索引缓存：`index(table, key)` 结果缓存，多条规则复用同一份索引。
"""
from datetime import date

from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models.approval import ApprovalRecord
from app.models.contract import Contract
from app.models.declaration import Declaration
from app.models.invoice import Invoice
from app.models.logistics import Logistics
from app.models.payment import Payment
from app.models.rule_def import RuleDef


# 流名 → (ORM 模型, 主日期字段)
STREAM_MAP = {
    "contract": (Contract, "contract_date"),
    "declaration": (Declaration, "customs_date"),
    "payment": (Payment, "payment_date"),
    "invoice": (Invoice, "issue_date"),
    "logistics": (Logistics, "ship_date"),
    "approval": (ApprovalRecord, "approve_date"),
}


class DetectionContext:
    """
    一次检测执行内共享的只读上下文。
    `db` 由调用方（detection_service）持有，规则函数不要 commit / rollback。
    """

    def __init__(
        self,
        db: Session,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        rule_thresholds: Optional[dict[int, dict]] = None,
    ):
        self.db = db
        self.date_from = date_from
        self.date_to = date_to
        self._cache: dict[str, list] = {}
        self._index_cache: dict[tuple[str, str], dict[str, list]] = {}
        self._rule_thresholds = rule_thresholds or {}

    # ---------- 内部：按流名查库 ----------
    def _load(self, stream: str) -> list:
        if stream in self._cache:
            return self._cache[stream]

        model, date_col = STREAM_MAP[stream]
        col = getattr(model, date_col)
        q = self.db.query(model)

        if self.date_from is not None or self.date_to is not None:
            from sqlalchemy import or_

            # NULL 行始终保留；有值的行必须落在 [date_from, date_to] 区间内
            cond = col.is_(None)
            if self.date_from is not None and self.date_to is not None:
                cond = or_(cond, col.between(self.date_from, self.date_to))
            elif self.date_from is not None:
                cond = or_(cond, col >= self.date_from)
            else:
                cond = or_(cond, col <= self.date_to)
            q = q.filter(cond)

        rows = q.all()
        self._cache[stream] = rows
        return rows

    # ---------- 六流访问器 ----------
    def contracts(self) -> list[Contract]:
        return self._load("contract")

    def declarations(self) -> list[Declaration]:
        return self._load("declaration")

    def payments(self) -> list[Payment]:
        return self._load("payment")

    def invoices(self) -> list[Invoice]:
        return self._load("invoice")

    def logistics(self) -> list[Logistics]:
        return self._load("logistics")

    def approvals(self) -> list[ApprovalRecord]:
        return self._load("approval")

    # ---------- 通用索引 ----------
    def index(self, stream: str, key: str) -> dict[Any, list]:
        """
        按某字段建索引，如 ctx.index("payment", "contract_no")。
        空值（None）自动跳过，不参与分组。
        """
        cache_key = (stream, key)
        if cache_key in self._index_cache:
            return self._index_cache[cache_key]

        buckets: dict[Any, list] = {}
        for row in self._load(stream):
            v = getattr(row, key, None)
            if v is None:
                continue
            buckets.setdefault(v, []).append(row)

        self._index_cache[cache_key] = buckets
        return buckets

    # ---------- 汇总信息 ----------
    def transaction_ids(self) -> set[str]:
        """六流中出现的 transaction_id 去重集合（用于 transaction_count）。"""
        ids: set[str] = set()
        for stream in STREAM_MAP:
            for row in self._load(stream):
                tid = getattr(row, "transaction_id", None)
                if tid:
                    ids.add(tid)
        return ids

    def rule_threshold(self, rule_id: int) -> dict:
        """取该规则的 threshold_json（已合并用户通过 PATCH 改过的值）。"""
        if rule_id in self._rule_thresholds:
            return self._rule_thresholds[rule_id]

        rule = self.db.query(RuleDef).filter(RuleDef.id == rule_id).first()
        th = (rule.threshold_json if rule else None) or {}
        self._rule_thresholds[rule_id] = th
        return th
