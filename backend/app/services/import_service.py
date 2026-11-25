"""
app/services/import_service.py
==============================
Excel 导入模块核心。严格对齐 PROJECT_CONTEXT.md §6.2 + §10.1。

职责：
  1) 解析 Excel（openpyxl）/ CSV → 表头映射 → 行级校验 → 批量入库
  2) §10.1 transaction_id 自动对齐
  3) 写 import_task 审计
  4) 写 audit_log 审计日志
  5) 生成 openpyxl 模板（GET /import/template/{data_type}）

依赖：openpyxl（已在 requirements.txt）；pandas 未使用。
"""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime
from typing import Any, Optional, Type

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import (
    Contract, Declaration, Logistics, Payment, Invoice, ApprovalRecord,
    ImportTask, AuditLog, Anomaly, AnomalyEvidence,
)
from app.schemas.import_schema import ImportErrorItem, ImportResultData


# ============================================================
# 1. data_type → 模型 / 表名 映射
# ============================================================

DATA_TYPE_TO_MODEL: dict[str, Type] = {
    "contract":  Contract,
    "customs":   Declaration,   # 用户叫 customs（海关术语），DB 表叫 declaration
    "logistics": Logistics,
    "payment":   Payment,
    "invoice":   Invoice,
    "approval":  ApprovalRecord,
}

DATA_TYPE_TO_TABLE: dict[str, str] = {
    "contract":  "contract",
    "customs":   "declaration",
    "logistics": "logistics",
    "payment":   "payment",
    "invoice":   "invoice",
    "approval":  "approval_record",
}

# 业务主键 → 重复导入时的判定列（六类表统一走 Python 查询式 Upsert）
UPSERT_KEYS: dict[str, list[str]] = {
    "contract":  ["contract_no"],
    "customs":   ["declaration_no"],
    "payment":   ["payment_no"],
    "invoice":   ["invoice_no"],
    "logistics": ["shipment_no"],
    "approval":  ["transaction_id", "approval_type"],
}

# ============================================================
# 2. Excel 表头 → DB 字段映射（支持中文 / 英文别名）
#    多源匹配：key 是 Excel 列名（精确匹配），value 是 DB 字段名
#    每条规则在模板生成和导入解析两端共用一份 dict
# ============================================================

HEADER_ALIASES: dict[str, dict[str, str]] = {
    "contract": {
        "合同编号":        "contract_no",
        "合同号":          "contract_no",
        "contract_no":     "contract_no",
        "transaction_id":  "transaction_id",
        "交易号":          "transaction_id",
        "合同签订日期":    "contract_date",
        "合同日期":        "contract_date",
        "contract_date":   "contract_date",
        "客户名称":        "customer_name",
        "客户":            "customer_name",
        "customer_name":   "customer_name",
        "客户国别":        "customer_country",
        "customer_country":"customer_country",
        "供应商名称":      "supplier_name",
        "供应商":          "supplier_name",
        "supplier_name":   "supplier_name",
        "供应商国别":      "supplier_country",
        "supplier_country":"supplier_country",
        "合同金额":        "amount",
        "金额":            "amount",
        "amount":          "amount",
        "币种":            "currency",
        "currency":        "currency",
        "货描":            "product_desc",
        "product_desc":    "product_desc",
        "审批状态":        "approval_status",
        "approval_status": "approval_status",
    },

    "customs": {   # declaration
        "报关单号":        "declaration_no",
        "报关单":          "declaration_no",
        "declaration_no":  "declaration_no",
        "transaction_id":  "transaction_id",
        "交易号":          "transaction_id",
        "合同编号":        "contract_no",
        "合同号":          "contract_no",
        "contract_no":     "contract_no",
        "海关放行日期":    "customs_date",
        "报关日期":        "customs_date",
        "customs_date":    "customs_date",
        "贸易国别":        "trade_country",
        "trade_country":   "trade_country",
        "报关币种":        "customs_currency",
        "币种":            "customs_currency",
        "customs_currency":"customs_currency",
        "报关金额":        "declaration_amount",
        "declaration_amount":"declaration_amount",
        "方向":            "direction",
        "进出口方向":      "direction",
        "direction":       "direction",
    },

    "logistics": {
        "transaction_id":  "transaction_id",
        "交易号":          "transaction_id",
        "提单号":          "shipment_no",
        "运单号":          "shipment_no",
        "shipment_no":     "shipment_no",
        "起运港":          "origin_port",
        "origin_port":     "origin_port",
        "目的港":          "dest_port",
        "dest_port":       "dest_port",
        "发运日期":        "ship_date",
        "ship_date":       "ship_date",
        "到港日期":        "arrival_date",
        "arrival_date":    "arrival_date",
        "运输方式":        "transport_mode",
        "transport_mode":  "transport_mode",
    },

    "payment": {
        "流水号":          "payment_no",
        "payment_no":      "payment_no",
        "transaction_id":  "transaction_id",
        "交易号":          "transaction_id",
        "合同编号":        "contract_no",
        "合同号":          "contract_no",
        "contract_no":     "contract_no",
        "收付日期":        "payment_date",
        "payment_date":    "payment_date",
        "方向":            "direction",
        "收付方向":        "direction",
        "direction":       "direction",
        "付款方":          "payer_name",
        "payer_name":      "payer_name",
        "收款方":          "payee_name",
        "payee_name":      "payee_name",
        "金额":            "amount",
        "amount":          "amount",
        "币种":            "currency",
        "currency":        "currency",
        "支付方式":        "payment_method",
        "payment_method":  "payment_method",
    },

    "invoice": {
        "发票号":          "invoice_no",
        "invoice_no":      "invoice_no",
        "transaction_id":  "transaction_id",
        "交易号":          "transaction_id",
        "开票日期":        "issue_date",
        "issue_date":      "issue_date",
        "开票方":          "issuer_name",
        "issuer_name":     "issuer_name",
        "受票方":          "receiver_name",
        "receiver_name":   "receiver_name",
        "不含税金额":      "amount",
        "金额":            "amount",
        "amount":          "amount",
        "税额":            "tax_amount",
        "tax_amount":      "tax_amount",
        "含税合计":        "total_amount",
        "total_amount":    "total_amount",
    },

    "approval": {   # approval_record
        "transaction_id":  "transaction_id",
        "交易号":          "transaction_id",
        "合同编号":        "contract_no",
        "合同号":          "contract_no",
        "contract_no":     "contract_no",
        "审批类型":        "approval_type",
        "approval_type":   "approval_type",
        "审批人":          "approver",
        "approver":        "approver",
        "审批日期":        "approve_date",
        "approve_date":    "approve_date",
        "决策":            "decision",
        "decision":        "decision",
        "备注":            "remark",
        "remark":          "remark",
    },
}

# ============================================================
# 3. 必填字段（NOT NULL 列清单，手工维护，避免 SQL 反射复杂）
#    来自 PROJECT_CONTEXT.md §4 每张表的 NOT NULL 声明
# ============================================================

REQUIRED_FIELDS: dict[str, list[str]] = {
    "contract":  ["contract_no", "contract_date", "customer_name",
                  "supplier_name", "amount", "currency"],
    "customs":   ["declaration_no", "customs_date", "customs_currency",
                  "declaration_amount"],
    "logistics": ["origin_port", "dest_port"],
    "payment":   ["payment_no", "payment_date", "direction", "payer_name",
                  "payee_name", "amount", "currency"],
    "invoice":   ["invoice_no", "amount", "total_amount"],
    "approval":  [],  # approve_date 允许 NULL —— 规则 12 就是检测这种情况
}

# ============================================================
# 4. 枚举值约束（来自 ORM 模型的 CheckConstraint）
#    key: data_type + 字段名，value: 允许值列表
# ============================================================

ENUM_VALUES: dict[tuple[str, str], list[str]] = {
    ("customs",   "direction"): ["import", "export"],
    ("payment",   "direction"): ["pay", "receive"],
    ("contract",  "approval_status"): ["approved", "pending", "rejected"],
    ("approval",  "decision"): ["approve", "reject"],
}

# ============================================================
# 5. 类型标记 —— 哪些字段需要日期解析 / 金额解析
#    用于生成模板示例 + 校验
# ============================================================

DATE_FIELDS: dict[str, list[str]] = {
    "contract":  ["contract_date"],
    "customs":   ["customs_date"],
    "logistics": ["ship_date", "arrival_date"],
    "payment":   ["payment_date"],
    "invoice":   ["issue_date"],
    "approval":  ["approve_date"],
}

AMOUNT_FIELDS: dict[str, list[str]] = {
    "contract":  ["amount"],
    "customs":   ["declaration_amount"],
    "payment":   ["amount"],
    "invoice":   ["amount", "tax_amount", "total_amount"],
}


# ============================================================
# 6. 底层解析工具
# ============================================================

def _parse_date(cell_value: Any) -> Optional[date]:
    """openpyxl cell → date；支持 openpyxl date cell / 字符串 / datetime。"""
    if cell_value is None or cell_value == "":
        return None
    if isinstance(cell_value, datetime):
        return cell_value.date()
    if isinstance(cell_value, date):
        return cell_value
    if isinstance(cell_value, str):
        s = cell_value.strip()
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
    raise ValueError(f"日期无法解析：{cell_value!r}")


def _parse_amount(cell_value: Any) -> Optional[float]:
    """金额 → float；去千分位、去货币符号（¥ $ € CNY 等）。"""
    if cell_value is None or cell_value == "":
        return None
    if isinstance(cell_value, (int, float)):
        return float(cell_value)
    if isinstance(cell_value, str):
        s = re.sub(r"[^\d.\-]", "", cell_value.replace(",", ""))
        if s == "" or s == "-":
            raise ValueError(f"金额无法解析：{cell_value!r}")
        return float(s)
    raise ValueError(f"金额无法解析：{cell_value!r}")


def _read_csv_rows(file_bytes: bytes) -> list[list[Any]]:
    """CSV 字节流 → 二维行列表；编码兼容 utf-8-sig / utf-8 / gbk。"""
    text: Optional[str] = None
    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            text = file_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("CSV 编码无法识别，请另存为 UTF-8 或 GBK 后重试")
    return [list(row) for row in csv.reader(io.StringIO(text))]


def _as_str(cell_value: Any) -> Optional[str]:
    """openpyxl cell → 干净字符串；None 保留。"""
    if cell_value is None:
        return None
    if isinstance(cell_value, str):
        s = cell_value.strip()
        return s or None
    # openpyxl 对数字日期会给浮点序列号，跳过（parse_date 走上面的分支）
    return str(cell_value).strip() or None


def _resolve_db_table(data_type: str) -> str:
    """customs → declaration，其余直通。"""
    if data_type not in DATA_TYPE_TO_MODEL:
        raise KeyError(f"data_type 非法：{data_type}，允许值：{list(DATA_TYPE_TO_MODEL)}")
    return DATA_TYPE_TO_TABLE[data_type]


def _build_header_map(data_type: str, excel_headers: list[str]) -> dict[int, str]:
    """Excel 列索引 → DB 字段名。未识别列返回 None（跳过）。"""
    alias = HEADER_ALIASES[data_type]
    col_map: dict[int, str] = {}
    for idx, h in enumerate(excel_headers):
        if h is None:
            continue
        clean = str(h).strip()
        field = alias.get(clean) or alias.get(clean.lower())
        if field:
            col_map[idx] = field
    return col_map


# ============================================================
# 7. transaction_id 自动对齐（§10.1 硬约束）
# ============================================================

def _auto_assign_transaction_id(data_type: str, row: dict[str, Any]) -> Optional[str]:
    """§10.1：transaction_id 缺失则自动补。"""
    tid = row.get("transaction_id")
    if tid and str(tid).strip():
        return str(tid).strip()
    # 优先用 contract_no
    cn = row.get("contract_no")
    if cn and str(cn).strip():
        return f"TX-{str(cn).strip()}"
    # 最后兜底：用 data_type（或 db_table）
    db_table = _resolve_db_table(data_type)
    return f"TX-{db_table}-auto"   # 同一批次可能重复，后面 bulk_insert_mappings 时 DB 会给 unique 约束报错


# ============================================================
# 8. 单行校验 & 类型转换
# ============================================================

def _validate_and_convert_row(
    data_type: str, row_num: int, row: dict[str, Any]
) -> tuple[Optional[dict[str, Any]], list[ImportErrorItem]]:
    """返回 (clean_dict, errors)。clean_dict 是 None = 该行失败。"""
    errors: list[ImportErrorItem] = []
    clean: dict[str, Any] = {}

    model_cls = DATA_TYPE_TO_MODEL[data_type]
    date_fields = set(DATE_FIELDS.get(data_type, []))
    amount_fields = set(AMOUNT_FIELDS.get(data_type, []))
    required = set(REQUIRED_FIELDS.get(data_type, []))

    for field, raw in row.items():
        # ---------- 必填 ----------
        if field in required and (raw is None or raw == ""):
            errors.append(ImportErrorItem(
                row_num=row_num, field=field, reason=f"{field} 必填字段为空"
            ))
            clean[field] = None
            continue

        # ---------- 类型转换 ----------
        value: Any
        try:
            if field in date_fields:
                value = _parse_date(raw)
            elif field in amount_fields:
                value = _parse_amount(raw)
            else:
                value = _as_str(raw)
        except ValueError as e:
            errors.append(ImportErrorItem(
                row_num=row_num, field=field, reason=str(e)
            ))
            clean[field] = None
            continue

        # ---------- 枚举 ----------
        if (data_type, field) in ENUM_VALUES and value is not None:
            allowed = ENUM_VALUES[(data_type, field)]
            if value not in allowed:
                errors.append(ImportErrorItem(
                    row_num=row_num, field=field,
                    reason=f"枚举值非法 {value!r}，允许值：{allowed}"
                ))
                clean[field] = None
                continue

        clean[field] = value

    if errors:
        return None, errors
    return clean, errors


# ============================================================
# 8.5 Upsert：纯 Python 查询式覆盖更新（跨 SQLite / PostgreSQL）
# ============================================================

def _upsert_by_lookup(
    db: Session,
    model_cls: Type,
    key_cols: list[str],
    rows: list[dict[str, Any]],
) -> int:
    """六类表统一的 Upsert：
      逐行按业务键查询 → 命中则 update 对应字段，未命中则 insert。
      不依赖数据库的 UNIQUE 约束或 ON CONFLICT 语法，SQLite / PostgreSQL 行为一致。
    """
    if not rows:
        return 0

    # ① 只查询本批涉及的键，避免全表加载
    key_values = [tuple(row.get(c) for c in key_cols) for row in rows]
    first_col = getattr(model_cls, key_cols[0])
    first_vals = {k[0] for k in key_values if k[0] is not None}
    has_null = any(k[0] is None for k in key_values)

    query = db.query(model_cls)
    if first_vals and has_null:
        query = query.filter(or_(first_col.in_(first_vals), first_col.is_(None)))
    elif first_vals:
        query = query.filter(first_col.in_(first_vals))
    else:
        query = query.filter(first_col.is_(None))

    existing: dict[tuple, Any] = {
        tuple(getattr(obj, c) for c in key_cols): obj
        for obj in query.all()
    }

    # ② 逐行 update / insert
    for row, key in zip(rows, key_values):
        obj = existing.get(key)
        if obj is None:
            obj = model_cls(**row)
            db.add(obj)
            existing[key] = obj   # 同批次内再出现相同键时走 update 分支
        else:
            for col, val in row.items():
                if col not in key_cols:
                    setattr(obj, col, val)

    db.flush()
    return len(rows)


def _upsert_rows(
    db: Session,
    data_type: str,
    model_cls: Type,
    rows: list[dict[str, Any]],
) -> int:
    """按 UPSERT_KEYS 定义的业务主键执行 Upsert，六类表逻辑完全一致。"""
    if not rows:
        return 0
    return _upsert_by_lookup(db, model_cls, UPSERT_KEYS[data_type], rows)


# ============================================================
# 9. 主入口：导入
# ============================================================

def do_import(
    db: Session,
    data_type: str,
    file_bytes: bytes,
    file_name: str,
    skip_header: bool = False,
) -> ImportResultData:
    """
    主流程：openpyxl → 表头匹配 → 逐行校验 → 批量 INSERT → 写 audit_log。
    事务：全部在一个 commit 内，任何一行失败只记 errors，不回滚其他成功行。
    """
    if data_type not in DATA_TYPE_TO_MODEL:
        raise ValueError(
            f"data_type 非法：{data_type}；允许值：{list(DATA_TYPE_TO_MODEL)}"
        )

    model_cls = DATA_TYPE_TO_MODEL[data_type]
    db_table = DATA_TYPE_TO_TABLE[data_type]

    # ---- 解析文件（Excel / CSV）----
    is_csv = file_name.lower().endswith(".csv")
    wb = None
    if is_csv:
        rows_iter = _read_csv_rows(file_bytes)
    else:
        wb = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        ws = wb.active
        rows_iter = list(ws.iter_rows(values_only=True))

    if not rows_iter:
        # 空文件：写一条 import_task 返回
        if wb is not None:
            wb.close()
        task = ImportTask(
            table_name=db_table, file_name=file_name,
            row_count=0, success_count=0, error_count=0, status="done",
        )
        db.add(task); db.commit()
        return ImportResultData(
            data_type=data_type, db_table=db_table, file_name=file_name,
            row_count=0, success_count=0, error_count=0, errors=[],
            import_task_id=task.id,
        )

    # ---- 表头 ----
    header_row_idx = 0 if not skip_header else 0   # skip_header 暂未用
    excel_headers = [str(c).strip() if c is not None else "" for c in rows_iter[header_row_idx]]
    col_map = _build_header_map(data_type, excel_headers)

    # ---- 遍历数据行 ----
    raw_data_rows = rows_iter[1:]
    result: list[dict[str, Any]] = []
    all_errors: list[ImportErrorItem] = []
    success_rows: list[dict[str, Any]] = []

    # 同一 Excel 内的 auto-assign 序号（避免同批次多个 TX-{table}-auto 唯一冲突）
    auto_counter = 0

    for i, row in enumerate(raw_data_rows):
        row_num = header_row_idx + 1 + i + 1   # Excel 原始行号（含表头）
        # 空行跳过
        if all(c is None or c == "" for c in row):
            continue

        # raw dict：col_idx → value 映射到 db field
        raw: dict[str, Any] = {}
        for col_idx, field in col_map.items():
            raw[field] = row[col_idx] if col_idx < len(row) else None

        clean, errs = _validate_and_convert_row(data_type, row_num, raw)
        all_errors.extend(errs)
        if clean is None:
            continue

        # transaction_id 对齐
        tid = _auto_assign_transaction_id(data_type, clean)
        if tid.startswith(f"TX-{db_table}-auto"):
            auto_counter += 1
            tid = f"{tid}-{auto_counter:03d}"
        clean["transaction_id"] = tid
        success_rows.append(clean)

    # ---- 批量 Upsert（重复导入覆盖更新，不再是 UNIQUE 直接报错）----
    success_count = 0
    if success_rows:
        try:
            success_count = _upsert_rows(db, data_type, model_cls, success_rows)
        except Exception as e:
            # 极少数情况：NOT NULL / CHECK / FK 约束等
            db.rollback()
            all_errors.append(ImportErrorItem(
                row_num=0, field="__batch__",
                reason=f"批量入库失败：{e}",
            ))
            success_count = 0
            success_rows = []

    row_count = len(raw_data_rows)
    error_count = len(all_errors)

    # ---- import_task ----
    task_obj = ImportTask(
        table_name=db_table, file_name=file_name,
        row_count=row_count, success_count=success_count,
        error_count=error_count,
        status="done" if error_count == 0 else "done_with_errors",
    )
    db.add(task_obj)
    db.flush()
    task_id = task_obj.id   # ORM flush 后 id 已填充（跨 PG/SQLite 兼容）

    # ---- audit_log ----
    result_json = {
        "data_type": data_type,
        "db_table": db_table,
        "file_name": file_name,
        "row_count": row_count,
        "success_count": success_count,
        "error_count": error_count,
        "errors": [e.model_dump() for e in all_errors],
    }
    audit_obj = AuditLog(
        actor="system", action="import",
        target=f"{data_type}:{file_name}",
        detail=json.dumps(result_json, ensure_ascii=False),
    )
    db.add(audit_obj)
    db.flush()
    audit_id = audit_obj.id

    db.commit()
    if wb is not None:
        wb.close()

    return ImportResultData(
        data_type=data_type,
        db_table=db_table,
        file_name=file_name,
        row_count=row_count,
        success_count=success_count,
        error_count=error_count,
        errors=all_errors,
        import_task_id=task_id,
        audit_log_id=audit_id,
    )


# ============================================================
# 10. 清空某类数据（按 Tab 清表）
# ============================================================

def clear_data_type(db: Session, data_type: str) -> dict:
    """
    清空 data_type 对应的业务表，并写 audit_log。

    合同表额外做一次派生数据清理：删除这些 transaction_id 已产生的异常记录
    （含证据），否则台账会统计到无主异常。报关/资金等其他表只删本表。
    """
    model_cls = DATA_TYPE_TO_MODEL.get(data_type)
    if model_cls is None:
        raise ValueError(f"data_type 非法：{data_type}；允许值：{list(DATA_TYPE_TO_MODEL)}")

    db_table = DATA_TYPE_TO_TABLE[data_type]
    deleted_anomalies = 0
    deleted_children = 0

    if data_type == "contract":
        txids = [
            row[0]
            for row in db.query(Contract.transaction_id)
            .filter(Contract.transaction_id.isnot(None))
            .all()
        ]
        if txids:
            anomaly_ids = [
                row[0]
                for row in db.query(Anomaly.id).filter(Anomaly.transaction_id.in_(txids)).all()
            ]
            if anomaly_ids:
                db.query(AnomalyEvidence).filter(
                    AnomalyEvidence.anomaly_id.in_(anomaly_ids)
                ).delete(synchronize_session=False)
                db.query(Anomaly).filter(Anomaly.id.in_(anomaly_ids)).delete(
                    synchronize_session=False
                )
                deleted_anomalies = len(anomaly_ids)

        # 先删子表：declaration 通过 contract_no 外键引用 contract。
        # SQLite 默认不校验外键，PostgreSQL 会直接拦截 DELETE contract。
        deleted_children = db.query(Declaration).filter(
            Declaration.contract_no.isnot(None)
        ).delete(synchronize_session=False)

    deleted_rows = db.query(model_cls).delete(synchronize_session=False)

    db.add(AuditLog(
        actor="system", action="data_clear", target=f"{data_type}:{db_table}",
        detail=json.dumps({
            "data_type": data_type,
            "db_table": db_table,
            "deleted_rows": deleted_rows,
            "deleted_anomalies": deleted_anomalies,
            "deleted_children": deleted_children,
        }, ensure_ascii=False),
    ))
    db.commit()

    return {
        "data_type": data_type,
        "db_table": db_table,
        "deleted_rows": deleted_rows,
        "deleted_anomalies": deleted_anomalies,
    }


# ============================================================
# 11. 模板生成
# ============================================================

def generate_template(data_type: str) -> tuple[bytes, str]:
    """
    返回 (xlsx_bytes, suggested_filename)。
    模板特征：表头行 + 1 行示例数据 + 表头样式（加粗 + 浅灰底 + 自动列宽）。
    """
    if data_type not in DATA_TYPE_TO_MODEL:
        raise ValueError(f"data_type 非法：{data_type}")

    alias = HEADER_ALIASES[data_type]
    db_fields = list(alias.values())            # 去重但保序
    seen: list[str] = []
    for f in db_fields:
        if f not in seen:
            seen.append(f)
    db_fields = seen

    # 反查：db_field → 第一个出现的中文表头（模板用中文更友好）
    db_to_chinese: dict[str, str] = {}
    for excel_h, db_f in alias.items():
        if db_f not in db_to_chinese:
            db_to_chinese[db_f] = excel_h

    headers = [db_to_chinese[f] for f in db_fields]

    # 示例行
    example_row = _sample_row(data_type, db_fields)

    wb = Workbook()
    ws = wb.active
    ws.title = f"{data_type}_import"

    # 表头样式
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="305496")
    header_align = Alignment(horizontal="center", vertical="center")

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align

    ws.append(example_row)

    # 列宽（简单按表头长度估算）
    for col_idx, h in enumerate(headers, 1):
        ws.column_dimensions[ws.cell(row=1, column=col_idx).column_letter].width = max(12, min(30, len(h) + 4))

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    fn = f"{data_type}_import_template.xlsx"
    return buf.read(), fn


def _sample_row(data_type: str, db_fields: list[str]) -> list[Any]:
    """示例数据（仅供模板占位，用户可自行修改）。"""
    samples: dict[str, Any] = {
        "transaction_id": "TX-DEMO-001",
        "contract_no": "HT2025001",
        "contract_date": date(2025, 1, 15),
        "customer_name": "示例客户有限公司",
        "customer_country": "CN",
        "supplier_name": "示例供应商有限公司",
        "supplier_country": "SG",
        "amount": 1000000.00,
        "currency": "USD",
        "product_desc": "示例货物",
        "approval_status": "approved",
        "declaration_no": "BG2025001",
        "customs_date": date(2025, 1, 20),
        "trade_country": "SG",
        "customs_currency": "USD",
        "declaration_amount": 1000000.00,
        "direction": "export",
        "shipment_no": "BL2025001",
        "origin_port": "SHANGHAI",
        "dest_port": "SINGAPORE",
        "ship_date": date(2025, 1, 18),
        "arrival_date": date(2025, 1, 25),
        "transport_mode": "sea",
        "payment_no": "PAY2025001",
        "payment_date": date(2025, 2, 1),
        "payer_name": "示例客户有限公司",
        "payee_name": "示例供应商有限公司",
        "payment_method": "TT",
        "invoice_no": "INV2025001",
        "issue_date": date(2025, 1, 16),
        "issuer_name": "示例供应商有限公司",
        "receiver_name": "示例客户有限公司",
        "tax_amount": 130000.00,
        "total_amount": 1130000.00,
        "approval_type": "合同审批",
        "approver": "张三",
        "approve_date": date(2025, 1, 10),
        "decision": "approve",
        "remark": "示例备注",
    }
    return [samples.get(f, "") for f in db_fields]
