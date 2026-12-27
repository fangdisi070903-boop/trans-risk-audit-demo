"""
app/services/rule_service.py
============================
规则配置业务层：列表查询（可筛选）+ 部分更新（enabled / threshold_json）+ 审计留痕。

设计要点（对齐 PROJECT_CONTEXT.md §6.4）
  - 六类维度：DOC_CHECK 单证勾稽 / TIME_CHECK 时序校验 / LOOP_CHECK 路径闭环
              COUNTERPARTY 对手方画像 / PROFIT 收益结构 / TRACE 留痕核验
  - threshold_json 走 **合并** 语义：PATCH 只覆盖传入的 key，其余保留
  - 每次更新写一条 audit_log（actor=system, action=rule_update）
"""
import json

from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.rule_def import RuleDef
from app.schemas.rule_schema import RuleItem


# ---------- 六类维度中文名 ----------
CATEGORY_LABELS = {
    "DOC_CHECK": "单证勾稽",
    "TIME_CHECK": "时序校验",
    "LOOP_CHECK": "路径闭环",
    "COUNTERPARTY": "对手方画像",
    "PROFIT": "收益结构",
    "TRACE": "留痕核验",
}

VALID_CATEGORIES = set(CATEGORY_LABELS.keys())
VALID_RISK_LEVELS = {"HIGH", "MEDIUM", "LOW"}


# ---------- 业务异常 ----------
class RuleNotFoundError(Exception):
    """规则不存在 → code 4001"""


class RuleValidationError(Exception):
    """入参非法 → code 4002 / 4003"""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


# ---------- ORM → 对外视图 ----------
def _to_item(rule: RuleDef) -> RuleItem:
    return RuleItem(
        id=rule.id,
        rule_code=rule.rule_code,
        rule_name=rule.rule_name,
        category=rule.category,
        category_label=CATEGORY_LABELS.get(rule.category, rule.category),
        risk_level=rule.risk_level,
        threshold_json=rule.threshold_json or {},
        enabled=rule.enabled,
        description=rule.description,
        suggestion=rule.suggestion,
        handler_class=rule.handler_class,
        created_at=rule.created_at,
    )


# ---------- 查询 ----------
def list_rules(
    db: Session,
    category: Optional[str] = None,
    enabled: Optional[bool] = None,
    risk_level: Optional[str] = None,
) -> list[RuleItem]:
    """全部规则，按 id 升序（1~12）；三个筛选参数均可选。"""
    q = db.query(RuleDef)

    if category:
        cat = category.strip().upper()
        if cat not in VALID_CATEGORIES:
            raise RuleValidationError(
                4003,
                f"category 非法：{category}；允许值：{sorted(VALID_CATEGORIES)}",
            )
        q = q.filter(RuleDef.category == cat)

    if enabled is not None:
        q = q.filter(RuleDef.enabled == enabled)

    if risk_level:
        lvl = risk_level.strip().upper()
        if lvl not in VALID_RISK_LEVELS:
            raise RuleValidationError(
                4003,
                f"risk_level 非法：{risk_level}；允许值：{sorted(VALID_RISK_LEVELS)}",
            )
        q = q.filter(RuleDef.risk_level == lvl)

    return [_to_item(r) for r in q.order_by(RuleDef.id.asc()).all()]


# ---------- 更新 ----------
def update_rule(db: Session, rule_id: int, changes: dict[str, Any]) -> RuleItem:
    """
    部分更新一条规则。
    changes 来自 Pydantic 的 model_dump(exclude_unset=True)，只含用户显式传入的字段。
    """
    if not changes:
        raise RuleValidationError(4002, "请求体为空：至少传入 enabled / threshold_json / risk_level / suggestion 之一")

    rule = db.query(RuleDef).filter(RuleDef.id == rule_id).first()
    if rule is None:
        raise RuleNotFoundError(f"规则不存在：id={rule_id}")

    before = {
        "enabled": rule.enabled,
        "threshold_json": dict(rule.threshold_json or {}),
        "risk_level": rule.risk_level,
        "suggestion": rule.suggestion,
    }

    # ---- enabled ----
    if "enabled" in changes:
        rule.enabled = bool(changes["enabled"])

    # ---- threshold_json：合并语义，只覆盖传入的 key ----
    if "threshold_json" in changes:
        patch = changes["threshold_json"]
        if not isinstance(patch, dict):
            raise RuleValidationError(4003, "threshold_json 必须是 JSON 对象（dict）")
        merged = dict(rule.threshold_json or {})
        merged.update(patch)
        rule.threshold_json = merged

    # ---- risk_level ----
    if "risk_level" in changes:
        lvl = str(changes["risk_level"]).strip().upper()
        if lvl not in VALID_RISK_LEVELS:
            raise RuleValidationError(
                4003,
                f"risk_level 非法：{changes['risk_level']}；允许值：{sorted(VALID_RISK_LEVELS)}",
            )
        rule.risk_level = lvl

    # ---- suggestion ----
    if "suggestion" in changes:
        rule.suggestion = changes["suggestion"]

    after = {
        "enabled": rule.enabled,
        "threshold_json": dict(rule.threshold_json or {}),
        "risk_level": rule.risk_level,
        "suggestion": rule.suggestion,
    }

    # ---- 审计日志（与 §1.3 留痕要求一致） ----
    db.add(AuditLog(
        actor="system",
        action="rule_update",
        target=f"rule:{rule.id}",
        detail=json.dumps(
            {
                "rule_id": rule.id,
                "rule_code": rule.rule_code,
                "changed_fields": sorted(changes.keys()),
                "before": before,
                "after": after,
            },
            ensure_ascii=False,
        ),
    ))

    db.commit()
    db.refresh(rule)
    return _to_item(rule)
