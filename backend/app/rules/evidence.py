"""
app/rules/evidence.py
=====================
证据项构造小工具 —— 6 条规则共用，保证 anomaly_evidence 字段口径一致。

source_table 必须落在 anomaly_evidence 的 CHECK 白名单内：
('contract','declaration','payment','logistics','invoice','approval')
"""
import json

from typing import Any, Optional


def ev(
    source_table: str,
    source_id: Optional[int],
    source_no: Optional[str],
    field_name: str,
    field_value: Any,
    is_abnormal: bool,
    description: str,
) -> dict:
    """构造一条证据项。查无记录时请传 source_id=0 占位（DB 不允许 NULL）。"""
    if isinstance(field_value, (dict, list)):
        value_text = json.dumps(field_value, ensure_ascii=False, default=str)
    elif field_value is None:
        value_text = "NULL"
    else:
        value_text = str(field_value)

    return {
        "source_table": source_table,
        "source_id": int(source_id or 0),
        "source_no": source_no,
        "field_name": field_name,
        "field_value": value_text,
        "is_abnormal": bool(is_abnormal),
        "description": description,
    }
