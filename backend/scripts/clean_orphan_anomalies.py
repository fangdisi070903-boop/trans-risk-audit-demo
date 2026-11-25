#!/usr/bin/env python3
"""
清理孤儿异常：anomaly 中 transaction_id 在 contract 表已不存在的记录。

用法（必须指定与后端相同的 DATABASE_URL）：
  cd backend
  DATABASE_URL=sqlite:////path/to/app.db python3 scripts/clean_orphan_anomalies.py
  DATABASE_URL=sqlite:////path/to/app.db python3 scripts/clean_orphan_anomalies.py --execute

不加 --execute 时只统计，不删除。
"""
import argparse
import os
import sys

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402

# 异常对应的合同记录不存在 → 孤儿
# SQLite 的 DELETE 不支持表别名，故分别提供别名版 / 无别名版
ORPHAN_WHERE_ALIAS = """
    NOT EXISTS (
        SELECT 1 FROM contract c
        WHERE c.transaction_id = a.transaction_id
    )
"""
ORPHAN_WHERE = """
    NOT EXISTS (
        SELECT 1 FROM contract c
        WHERE c.transaction_id = anomaly.transaction_id
    )
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="清理孤儿异常及证据")
    parser.add_argument("--execute", action="store_true", help="实际执行删除（默认仅统计）")
    args = parser.parse_args()

    with engine.begin() as conn:
        orphan_count = conn.execute(text(
            f"SELECT COUNT(*) FROM anomaly a WHERE {ORPHAN_WHERE_ALIAS}"
        )).scalar() or 0
        orphan_txids = conn.execute(text(
            f"SELECT DISTINCT a.transaction_id FROM anomaly a WHERE {ORPHAN_WHERE_ALIAS}"
        )).scalars().all()

        print(f"孤儿异常：{orphan_count} 条")
        if orphan_txids:
            print(f"涉及交易号：{', '.join(str(t) for t in orphan_txids)}")

        if orphan_count == 0:
            print("无需清理")
            return 0
        if not args.execute:
            print("当前为预览模式，未删除。确认无误后追加 --execute 再执行。")
            return 0

        deleted_evidence = conn.execute(text(
            f"DELETE FROM anomaly_evidence WHERE anomaly_id IN "
            f"(SELECT a.id FROM anomaly a WHERE {ORPHAN_WHERE_ALIAS})"
        )).rowcount
        deleted_anomalies = conn.execute(text(
            f"DELETE FROM anomaly WHERE {ORPHAN_WHERE}"
        )).rowcount

        print(f"已删除孤儿异常 {deleted_anomalies} 条，关联证据 {deleted_evidence} 条")
        print("剩余异常：", conn.execute(text("SELECT COUNT(*) FROM anomaly")).scalar())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
