#!/usr/bin/env python3
"""
backend/scripts/init_rules.py
=============================
规则表初始化脚本：把 12 条 Demo 规则写入 rule_def。

用法（在 backend/ 目录下执行）：
    python scripts/init_rules.py              # 幂等：只补插缺失规则，已有规则（含改过的阈值）不动
    python scripts/init_rules.py --force      # 强制重置：清空 rule_def 后重灌 12 条
    python scripts/init_rules.py --check      # 只查看当前规则表，不写库

为什么用 Python 而不是 sql/init/*.sql：
  PostgreSQL 的 entrypoint-initdb.d 只在首次建库时执行，早于 create_all，
  rule_def 表还不存在会直接报错；ORM 方式跨 SQLite / PostgreSQL 都可用，
  且能复用 §5 的 SEED_ROWS 单一数据源。
"""
import argparse
import os
import sys

# 让脚本能 import app.*（从 backend/ 或仓库根目录执行都行）
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.database import Base, SessionLocal, engine                     # noqa: E402
from app.models.rule_def import RuleDef                                  # noqa: E402
from app.seed_rules import SEED_ROWS, seed_rule_def                      # noqa: E402
from app.services.rule_service import CATEGORY_LABELS                    # noqa: E402


def cmd_check() -> int:
    """打印当前 rule_def 内容（id / 编码 / 维度 / 风险等级 / 启用 / 阈值）。"""
    from sqlalchemy import inspect

    if not inspect(engine).has_table("rule_def"):
        print("⚠️  rule_def 表还不存在，请先执行：python scripts/init_rules.py")
        return 1

    with SessionLocal() as db:
        rows = db.query(RuleDef).order_by(RuleDef.id.asc()).all()
        if not rows:
            print("⚠️  rule_def 表为空，请先执行：python scripts/init_rules.py")
            return 1

        print(f"{'ID':<3} {'规则编码':<26} {'维度':<8} {'等级':<7} {'启用':<5} {'阈值'}")
        print("-" * 110)
        for r in rows:
            label = CATEGORY_LABELS.get(r.category, r.category)
            print(
                f"{r.id:<3} {r.rule_code:<26} {label:<8} {r.risk_level:<7} "
                f"{'是' if r.enabled else '否':<5} {r.threshold_json}"
            )
        print(f"\n共 {len(rows)} 条规则")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化 rule_def 12 条 Demo 规则")
    parser.add_argument("--force", action="store_true", help="清空后重灌（会丢弃手工改过的阈值/启停）")
    parser.add_argument("--check", action="store_true", help="只打印当前规则表，不写库")
    args = parser.parse_args()

    if args.check:
        return cmd_check()

    # 1) 建表（幂等，已存在则跳过）
    Base.metadata.create_all(bind=engine)

    # 2) 灌种子
    with SessionLocal() as db:
        inserted = seed_rule_def(db, force_reset=args.force)

    if args.force:
        print(f"🔥 --force：已清空并重灌 {len(SEED_ROWS)} 条规则")
    elif inserted:
        print(f"✅ 新增 {inserted} 条规则（缺失补齐模式）")
    else:
        print("ℹ️  12 条规则已存在，未做修改（用 --force 可强制重置）")

    print()
    return cmd_check()


if __name__ == "__main__":
    raise SystemExit(main())
