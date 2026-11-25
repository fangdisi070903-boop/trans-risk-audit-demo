"""
app/services/detection_service.py
=================================
检测执行引擎。严格对齐 PROJECT_CONTEXT.md §6.5。

流程：
  1) 解析规则清单（存在性 / 启用状态 / 是否已实现）
  2) 建 detection_batch(status='running') → 先 commit（任务可查）
  3) 构造 DetectionContext（懒加载六流），逐条规则执行
  4) 命中 → 写 anomaly + anomaly_evidence
  5) 回填批次 status='success'，写 audit_log
  6) 异常 → 批次置 'failed' 并 commit，抛 DetectionFailedError 给路由返回 5001
"""
import json
import time

from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.anomaly import Anomaly
from app.models.anomaly_evidence import AnomalyEvidence
from app.models.audit_log import AuditLog
from app.models.detection_batch import DetectionBatch
from app.models.rule_def import RuleDef
from app.rules import IMPLEMENTED_RULE_IDS, RULE_FUNCTIONS
from app.rules.context import DetectionContext
from app.schemas.detect_schema import (
    DetectResultData,
    RuleHitStat,
    SkippedRule,
)
from app.services.rule_service import RuleNotFoundError, RuleValidationError


class DetectionFailedError(Exception):
    """检测执行内部异常 → code 5001"""


# ---------- 规则清单解析 ----------
def _resolve_rules(
    db: Session, rule_ids: Optional[list[int]]
) -> tuple[list[RuleDef], dict[int, dict], list[SkippedRule]]:
    """
    返回 (执行清单, 每规则阈值, 跳过清单)。
    - 不传 rule_ids：执行全部「已启用 + 已实现」的规则
    - 传了 rule_ids：不存在 → 4001；已禁用 → 4003；未实现 → 跳过
    """
    rows = db.query(RuleDef).order_by(RuleDef.id.asc()).all()
    by_id = {r.id: r for r in rows}
    skipped: list[SkippedRule] = []

    if rule_ids is None:
        to_run: list[RuleDef] = []
        for r in rows:
            if r.id not in IMPLEMENTED_RULE_IDS:
                skipped.append(SkippedRule(rule_id=r.id, reason="规则未实现（无对应规则函数）"))
            elif not r.enabled:
                skipped.append(SkippedRule(rule_id=r.id, reason="规则已禁用"))
            else:
                to_run.append(r)
    else:
        if not rule_ids:
            raise RuleValidationError(4003, "rule_ids 为空：至少指定 1 条规则")

        missing = sorted({rid for rid in rule_ids if rid not in by_id})
        if missing:
            raise RuleNotFoundError(f"规则不存在：{missing}")

        to_run = []
        seen: set[int] = set()
        for rid in rule_ids:
            if rid in seen:
                continue
            seen.add(rid)
            rule = by_id[rid]
            if rid not in IMPLEMENTED_RULE_IDS:
                skipped.append(SkippedRule(rule_id=rid, reason="规则未实现（无对应规则函数）"))
            elif not rule.enabled:
                raise RuleValidationError(4003, f"规则已禁用，无法执行：id={rid}")
            else:
                to_run.append(rule)

    if not to_run:
        raise RuleValidationError(4003, "没有任何可执行的规则")

    thresholds = {r.id: (r.threshold_json or {}) for r in to_run}
    return to_run, thresholds, skipped


# ---------- 命中落库 ----------
def _persist_hits(
    db: Session,
    batch_id: int,
    rule: RuleDef,
    hits: list[dict],
) -> int:
    """把一条规则的命中写入 anomaly + anomaly_evidence，返回写入条数。

    同一 (规则, 交易) 只保留一条异常：已存在则跳过，保证同一批数据重复执行检测
    不会产生重复异常，同时保留原有的处置状态与处置记录。
    """
    existing = {
        row[0]
        for row in db.query(Anomaly.transaction_id)
        .filter(Anomaly.rule_id == rule.id)
        .all()
    }
    written = 0

    for hit in hits:
        txid = str(hit.get("transaction_id") or "")
        if not txid or txid in existing:
            continue  # 无业务对象 ID 的命中无法关联；已存在的命中不重复落库
        existing.add(txid)  # 同一次执行内同一笔交易的重复命中同样跳过

        # 风险等级 / 建议动作：以 rule_def 为准（§6.4 可配置），规则函数值兜底
        risk_level = rule.risk_level or hit.get("risk_level") or "MEDIUM"
        summary = hit.get("summary") or ""
        evidence = hit.get("evidence") or []

        anomaly = Anomaly(
            batch_id=batch_id,
            rule_id=rule.id,
            transaction_id=txid,
            risk_level=risk_level,
            status="pending",
            summary=summary,
            detail_json={
                "rule_code": rule.rule_code,
                "rule_name": rule.rule_name,
                "suggestion": rule.suggestion or hit.get("suggestion"),
                "evidence": evidence,
            },
        )
        db.add(anomaly)
        db.flush()  # 取 anomaly.id

        for item in evidence:
            db.add(AnomalyEvidence(
                anomaly_id=anomaly.id,
                source_table=item["source_table"],
                source_id=int(item.get("source_id") or 0),
                source_no=item.get("source_no"),
                field_name=item.get("field_name"),
                field_value=item.get("field_value"),
                is_abnormal=bool(item.get("is_abnormal")),
                description=item.get("description"),
            ))

        written += 1

    return written


# ---------- 主入口 ----------
def run_detection(
    db: Session,
    date_from: date,
    date_to: date,
    rule_ids: Optional[list[int]] = None,
    triggered_by: str = "manual",
) -> DetectResultData:
    """执行一次检测，返回任务 ID / 命中总数 / 各规则命中数。"""
    if date_from > date_to:
        raise RuleValidationError(4003, f"date_from({date_from}) 不能晚于 date_to({date_to})")

    to_run, thresholds, skipped = _resolve_rules(db, rule_ids)

    started_at = datetime.utcnow()
    t0 = time.perf_counter()

    # ① 先建任务并 commit —— 无论后面成功失败，任务都能查到
    batch = DetectionBatch(
        triggered_by=triggered_by,
        started_at=started_at,
        rules_executed=[r.id for r in to_run],
        status="running",
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    batch_id = batch.id

    try:
        # ② 执行规则
        context = DetectionContext(
            db=db,
            date_from=date_from,
            date_to=date_to,
            rule_thresholds=thresholds,
        )
        stats: list[RuleHitStat] = []
        total_hits = 0

        for rule in to_run:
            func = RULE_FUNCTIONS[rule.id]
            hits = func(context) or []
            written = _persist_hits(db, batch_id, rule, hits)
            stats.append(RuleHitStat(
                rule_id=rule.id,
                rule_code=rule.rule_code,
                rule_name=rule.rule_name,
                hit_count=written,
            ))
            total_hits += written

        transaction_count = len(context.transaction_ids())

        # ③ 回填批次
        finished_at = datetime.utcnow()
        batch = db.query(DetectionBatch).filter(DetectionBatch.id == batch_id).first()
        batch.status = "success"
        batch.finished_at = finished_at
        batch.total_transactions = transaction_count
        batch.hit_count = total_hits
        batch.rules_executed = [
            {"rule_id": s.rule_id, "rule_code": s.rule_code, "hit_count": s.hit_count}
            for s in stats
        ]

        # ④ 审计留痕
        db.add(AuditLog(
            actor="system",
            action="detect",
            target=f"batch:{batch_id}",
            detail=json.dumps(
                {
                    "batch_id": batch_id,
                    "date_from": str(date_from),
                    "date_to": str(date_to),
                    "rule_ids": [s.rule_id for s in stats],
                    "skipped_rules": [s.model_dump() for s in skipped],
                    "total_hits": total_hits,
                    "transaction_count": transaction_count,
                },
                ensure_ascii=False,
            ),
        ))
        db.commit()

        duration_ms = int((time.perf_counter() - t0) * 1000)
        return DetectResultData(
            batch_id=batch_id,
            status="success",
            date_from=date_from,
            date_to=date_to,
            total_hits=total_hits,
            rule_hit_counts=stats,
            transaction_count=transaction_count,
            skipped_rules=skipped,
            duration_ms=duration_ms,
            started_at=started_at,
            finished_at=finished_at,
        )

    except Exception as exc:  # noqa: BLE001 —— 统一兜底：标记 failed + 上抛 5001
        db.rollback()
        try:
            failed_batch = db.query(DetectionBatch).filter(DetectionBatch.id == batch_id).first()
            if failed_batch is not None:
                failed_batch.status = "failed"
                failed_batch.finished_at = datetime.utcnow()
                failed_batch.hit_count = 0
                db.add(AuditLog(
                    actor="system",
                    action="detect",
                    target=f"batch:{batch_id}",
                    detail=json.dumps({"batch_id": batch_id, "error": str(exc)}, ensure_ascii=False),
                ))
                db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()

        raise DetectionFailedError(f"检测执行失败：{exc}") from exc
