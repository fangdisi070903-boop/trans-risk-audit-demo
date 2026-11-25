#!/usr/bin/env python3
"""
gen_approval_test_excel.py
==========================
生成【测试数据_审批.xlsx】，与当前 10 笔测试交易（TX-2026-0001 ~ 0010）关联。

数据设计
  第 1 笔  TX-2026-0001  正常审批：合同审批 / 王立群 / 2026-03-02 / approve
  第 2 笔  TX-2026-0002  正常审批：合同审批 / 李静   / 2026-03-20 / approve
  第 3 笔  TX-2026-0003  正常审批：合同审批 / 张伟   / 2026-06-02 / approve
  第 4 笔  TX-2026-0004  ❌ 故意不生成审批记录 → 规则12 决策审批与系统留痕缺失
  第 5 笔  TX-2026-0005  正常审批：合同审批 / 黄璐   / 2026-08-03 / approve
  第 6~10 笔 TX-2026-0006 ~ 0010  正常审批（干净数据，用于稀释客户集中度）

用法
  1) pip3 install openpyxl
  2) python3 gen_approval_test_excel.py            # 输出到当前目录
     python3 gen_approval_test_excel.py /path/dir  # 或指定输出目录
  3) 得到 测试数据_审批.xlsx，在「数据导入 → 审批」Tab 上传即可

表头说明（与后端 approval_record 表字段一致，支持中英文别名）
  transaction_id / 合同编号 / 审批类型 / 审批人 / 审批日期 / 决策 / 备注
  规则12 只认 approval_type='合同审批' 且 approve_date 非空的记录。
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

OUTPUT_NAME = "测试数据_审批.xlsx"

HEADERS = ["transaction_id", "合同编号", "审批类型", "审批人", "审批日期", "决策", "备注"]

# 第 4 笔 TX-2026-0004 刻意缺失
ROWS = [
    ("TX-2026-0001", "HT-2026-0001", "合同审批", "王立群", date(2026, 3, 2),  "approve", "合同审批通过"),
    ("TX-2026-0002", "HT-2026-0002", "合同审批", "李静",   date(2026, 3, 20), "approve", "合同审批通过"),
    ("TX-2026-0003", "HT-2026-0003", "合同审批", "张伟",   date(2026, 6, 2),  "approve", "合同审批通过"),
    ("TX-2026-0005", "HT-2026-0005", "合同审批", "黄璐",   date(2026, 8, 3),  "approve", "合同审批通过"),
    ("TX-2026-0006", "HT-2026-0006", "合同审批", "陈昊",   date(2026, 2, 5),  "approve", "合同审批通过"),
    ("TX-2026-0007", "HT-2026-0007", "合同审批", "周敏",   date(2026, 4, 8),  "approve", "合同审批通过"),
    ("TX-2026-0008", "HT-2026-0008", "合同审批", "赵凯",   date(2026, 5, 6),  "approve", "合同审批通过"),
    ("TX-2026-0009", "HT-2026-0009", "合同审批", "孙婷",   date(2026, 9, 2),  "approve", "合同审批通过"),
    ("TX-2026-0010", "HT-2026-0010", "合同审批", "林峰",   date(2026, 10, 6), "approve", "合同审批通过"),
]

COLUMN_WIDTHS = [18, 18, 14, 12, 14, 12, 24]


def build(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "approval_import"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="305496")
    header_align = Alignment(horizontal="center", vertical="center")

    ws.append(HEADERS)
    for col_idx in range(1, len(HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    for row in ROWS:
        ws.append(list(row))

    # 日期列按 yyyy-mm-dd 显示
    for r in range(2, len(ROWS) + 2):
        ws.cell(row=r, column=5).number_format = "yyyy-mm-dd"

    for idx, width in enumerate(COLUMN_WIDTHS, 1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    ws.freeze_panes = "A2"
    wb.save(path)


def main() -> int:
    out_dir = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.cwd()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / OUTPUT_NAME
    build(out_path)

    print(f"已生成：{out_path}\n")
    print(f"已写入 {len(ROWS)} 条审批记录（第4笔 TX-2026-0004 故意缺失）：")
    for row in ROWS:
        print(f"  {row[0]} / {row[1]}  {row[3]}  {row[4]:%Y-%m-%d}  decision={row[5]}")
    print("\n导入后执行检测，预期规则12 仅命中：TX-2026-0004")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
