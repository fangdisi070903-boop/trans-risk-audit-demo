"""
app/services/report_word_service.py
===================================
专项审计报告 Word 导出（GET /report/export/word）。

设计要点
  - 模板：项目根目录「模板.docx」（可用环境变量 AUDIT_REPORT_TEMPLATE 覆盖），
    逐段替换 *** 占位符，保留原段落字体/样式（仅改首个 run 的文字）。
  - 数据口径：
      * 筛查范围 = 未软删除的合同台账（contract.is_deleted = False）
      * 异常     = 与 GET /exceptions 同一筛选口径（复用 build_anomaly_query）
      * 业务笔数按交易单号去重；金额取命中交易对应合同的金额
  - 问题类别映射（模板「二、审计发现的主要问题」← 六类规则维度）：
      （一）与制度准则要求不一致 ← 单证勾稽 DOC_CHECK + 收益结构 PROFIT
      （二）内控存在缺陷         ← 时序校验 TIME_CHECK + 路径闭环 LOOP_CHECK
      （三）内控执行层面问题     ← 留痕核验 TRACE
      （四）提醒事项             ← 对手方画像 COUNTERPARTY（客户集中度）
  - 导出动作写审计日志：audit_log(action='report_export', target='report:word')
  - 文件名带时间戳：专项审计报告_YYYYMMDD_HHMMSS.docx
"""
from __future__ import annotations

import io
import json
import os

from datetime import date, datetime
from pathlib import Path
from typing import Optional

from docx import Document
from docx.text.paragraph import Paragraph
from sqlalchemy.orm import Session

from app.models.anomaly import Anomaly
from app.models.audit_log import AuditLog
from app.models.contract import Contract
from app.models.rule_def import RuleDef
from app.services.exception_service import build_anomaly_query
from app.services.rule_service import CATEGORY_LABELS

# ---------- 模板路径 ----------
DEFAULT_TEMPLATE = Path(__file__).resolve().parents[3] / "模板.docx"
TEMPLATE_PATH = Path(os.environ.get("AUDIT_REPORT_TEMPLATE", str(DEFAULT_TEMPLATE)))

# ---------- 报告抬头占位（真实使用时可改为配置项） ----------
ORG_NAME = "集团"
AUDIT_CENTER = "审计中心"
UPPER_REQUIREMENT = "上级关于开展虚假贸易排查清理专项工作的"
REPORT_RECIPIENT = "集团管理层"

# ---------- 问题类别 ← 规则维度 映射 ----------
PROBLEM_BUCKETS = [
    {"key": "b1", "title": "与制度准则要求不一致", "categories": ("DOC_CHECK", "PROFIT")},
    {"key": "b2", "title": "内控存在缺陷", "categories": ("TIME_CHECK", "LOOP_CHECK")},
    {"key": "b3", "title": "内控执行层面问题", "categories": ("TRACE",)},
]
REMINDER_CATEGORIES = ("COUNTERPARTY",)

RISK_LABELS = {"HIGH": "高风险", "MEDIUM": "中风险", "LOW": "低风险"}


# ============================================================
# 展示辅助
# ============================================================

def _trim(num_str: str) -> str:
    """'15.00' → '15'；'12.50' → '12.5'。"""
    if "." in num_str:
        num_str = num_str.rstrip("0").rstrip(".")
    return num_str


def _num(value: float) -> str:
    """数字 → 去尾零的两位小数字符串。"""
    return _trim(f"{float(value or 0):.2f}")


def fmt_money(value: float) -> str:
    """金额自动选单位：≥1亿用亿元，≥1万用万元，否则元。"""
    value = float(value or 0)
    if abs(value) >= 1e8:
        return f"{_num(value / 1e8)}亿元"
    if abs(value) >= 1e4:
        return f"{_num(value / 1e4)}万元"
    return f"{_num(round(value, 2))}元"


def fmt_pct(part: float, whole: float) -> str:
    if not whole:
        return "0"
    return _num(part / whole * 100)


def fmt_ym(d: Optional[date]) -> str:
    return f"{d.year}年{d.month}月" if d else "—"


def fmt_day(d: Optional[date]) -> str:
    return f"{d.year}年{d.month}月{d.day}日" if d else "—"


def set_paragraph_text(paragraph: Paragraph, text: str) -> None:
    """替换段落文字，保留首个 run 的字体/字号/加粗等格式。"""
    runs = paragraph.runs
    if runs:
        runs[0].text = text
        for r in runs[1:]:
            r.text = ""
    else:
        paragraph.add_run(text)


# ============================================================
# 数据采集
# ============================================================

class _Stats:
    """报告所需的全部统计数据。"""

    def __init__(self, db: Session):
        contracts = (
            db.query(Contract)
            .filter(Contract.is_deleted.is_(False))
            .all()
        )
        self.contract_count = len(contracts)
        self.total_amount = sum(float(c.amount or 0) for c in contracts)
        self.customer_count = len({c.customer_name for c in contracts if c.customer_name})
        dates = [c.contract_date for c in contracts if c.contract_date]
        self.date_min = min(dates) if dates else None
        self.date_max = max(dates) if dates else None
        # 交易号 → 合同金额（命中金额归属用）
        self.tx_amount: dict[str, float] = {
            c.transaction_id: float(c.amount or 0)
            for c in contracts if c.transaction_id
        }

        # 客户集中度（提醒事项用）
        by_customer: dict[str, float] = {}
        for c in contracts:
            by_customer[c.customer_name] = (
                by_customer.get(c.customer_name, 0.0) + float(c.amount or 0)
            )
        self.top_customers = sorted(by_customer.items(), key=lambda kv: kv[1], reverse=True)

        # 异常（与异常清单同一口径）+ 规则信息
        rows = (
            build_anomaly_query(db)
            .join(RuleDef, RuleDef.id == Anomaly.rule_id)
            .add_entity(RuleDef)
            .all()
        )
        # rows: [(Anomaly, RuleDef), ...]
        self.anomalies: list[tuple[Anomaly, RuleDef]] = rows

        self.hit_txids = {a.transaction_id for a, _ in rows}
        self.hit_count = len(self.hit_txids)
        self.hit_amount = sum(self.tx_amount.get(t, 0.0) for t in self.hit_txids)

        self.risk_txids: dict[str, set] = {"HIGH": set(), "MEDIUM": set(), "LOW": set()}
        for a, _ in rows:
            if a.risk_level in self.risk_txids:
                self.risk_txids[a.risk_level].add(a.transaction_id)

        # 各问题类别桶：命中交易集合 + 规则级明细
        self.buckets: list[dict] = []
        for spec in PROBLEM_BUCKETS:
            txids = {
                a.transaction_id for a, r in rows if r.category in spec["categories"]
            }
            rule_rows: dict[str, set] = {}
            for a, r in rows:
                if r.category in spec["categories"]:
                    rule_rows.setdefault(r.rule_name, set()).add(a.transaction_id)
            amount = sum(self.tx_amount.get(t, 0.0) for t in txids)
            self.buckets.append({
                **spec,
                "txids": txids,
                "count": len(txids),
                "amount": amount,
                "rules": rule_rows,  # rule_name -> txids
            })

        # 提醒事项（对手方画像）
        self.reminder_txids = {
            a.transaction_id for a, r in rows if r.category in REMINDER_CATEGORIES
        }

    def risk_amount(self, level: str) -> float:
        return sum(self.tx_amount.get(t, 0.0) for t in self.risk_txids[level])


# ============================================================
# 段落文案
# ============================================================

def _bucket_line(idx_cn: str, spec: dict, bucket: dict, s: _Stats) -> str:
    return (
        f"（{idx_cn}）{spec['title']}：{bucket['count']}笔、"
        f"{fmt_money(bucket['amount'])}，占收入的"
        f"{fmt_pct(bucket['amount'], s.total_amount)}%。"
    )


def _bucket_detail(bucket: dict, s: _Stats) -> str:
    if not bucket["rules"]:
        return "本次筛查未发现该类问题。"
    parts = [
        f"{name}{len(txids)}笔（{fmt_money(sum(s.tx_amount.get(t, 0.0) for t in txids))}）"
        for name, txids in sorted(bucket["rules"].items(), key=lambda kv: -len(kv[1]))
    ]
    return "其中：" + "；".join(parts) + "。"


def _main_paragraph(s: _Stats) -> str:
    cats = "、".join(CATEGORY_LABELS[c] for c in (
        "DOC_CHECK", "TIME_CHECK", "LOOP_CHECK", "COUNTERPARTY", "PROFIT", "TRACE"
    ) if c in CATEGORY_LABELS)
    return (
        f"根据{UPPER_REQUIREMENT}工作要求，{ORG_NAME}{AUDIT_CENTER}于"
        f"{fmt_ym(s.date_min)}至{fmt_ym(s.date_max)}，对{ORG_NAME}下属重点贸易企业"
        f"{fmt_day(s.date_min)}至{fmt_day(s.date_max)}期间全部贸易业务实施专项审计。"
        f"本次审计采取大数据建模分析方法，以12项异常维度模型（{cats}）对"
        f"{s.contract_count}笔业务筛查，对{s.customer_count}户交易对手做工商信息穿透。"
        f"现将主要情况报告如下："
    )


def _conclusion(s: _Stats) -> str:
    if s.hit_count == 0:
        return (
            f"审计认为：本次共筛查贸易业务{s.contract_count}笔，"
            f"涉及交易金额合计{fmt_money(s.total_amount)}，未命中异常维度模型，"
            f"相关业务在单证勾稽、流程闭环与留痕管理方面总体可控。"
        )
    h, m, l = (len(s.risk_txids["HIGH"]), len(s.risk_txids["MEDIUM"]),
               len(s.risk_txids["LOW"]))
    return (
        f"审计认为：本次共筛查贸易业务{s.contract_count}笔，"
        f"涉及交易金额合计{fmt_money(s.total_amount)}；命中异常{s.hit_count}笔"
        f"（按交易去重），其中高风险{h}笔、中风险{m}笔、低风险{l}笔，"
        f"涉及金额{fmt_money(s.hit_amount)}，占业务总金额的"
        f"{fmt_pct(s.hit_amount, s.total_amount)}%。"
        f"相关企业贸易业务在单证勾稽、流程闭环与留痕管理方面存在薄弱环节，"
        f"需按风险等级分类处置、限期整改。"
    )


def _reminder(s: _Stats) -> str:
    if s.total_amount <= 0:
        return "本次筛查未发现需要特别提醒的事项。"
    top5 = s.top_customers[:5]
    top5_share = sum(v for _, v in top5) / s.total_amount * 100
    top1_name, top1_amt = s.top_customers[0]
    top1_share = top1_amt / s.total_amount * 100
    base = (
        f"客户集中度方面：前五大客户业务金额占比{_trim(f'{top5_share:.2f}')}%，"
        f"最大客户「{top1_name}」占比{_trim(f'{top1_share:.2f}')}%，"
        f"建议关注交易对手多元化，防范单一客户依赖。"
    )
    if s.reminder_txids:
        base += f"本次有{len(s.reminder_txids)}笔业务触发客户集中度预警，已列入提醒清单。"
    return base


DEDUP_NOTE = (
    "同一笔贸易业务可能同时命中多个异常维度。本报告按业务笔数统计时已按交易单号去重；"
    "按命中次数统计时，同一业务会在不同问题类别中重复出现，"
    "审计底稿中已按交易归集全部命中记录及证据字段。"
)

ADVICE_FILLS = {
    "adv1": lambda s: (
        f"本次共发现高风险异常{len(s.risk_txids['HIGH'])}笔，"
        f"涉及金额{fmt_money(s.risk_amount('HIGH'))}，"
        f"建议逐笔明确整改责任人与整改时限，并复核相关决策审批链。"
        if s.risk_txids["HIGH"] else
        "本次未发现高风险异常，建议保持即查即改机制，对制度准则一致性问题常态化复核。"
    ),
    "adv2": lambda s: (
        f"本次筛查发现路径闭环类异常"
        f"{next(b['count'] for b in s.buckets if b['key'] == 'b2')}笔，"
        f"含合同执行不完整、货物流转证据缺失等情形，"
        f"建议将转口、离岸业务纳入统一制度管理，留存仓储物流证据链。"
    ),
    "adv3": lambda s: (
        f"建议对新合作客商开展工商、税务、司法涉诉穿透核查，"
        f"对集中度较高的存量客户（最大客户占比"
        f"{_trim(f'{(s.top_customers[0][1] / s.total_amount * 100) if s.total_amount else 0:.2f}')}%）"
        f"建立定期复评机制。"
    ),
    "adv4": lambda s: (
        f"本次发现单证勾稽类异常"
        f"{next(b['count'] for b in s.buckets if b['key'] == 'b1')}笔，"
        f"建议建立合同、报关、收付、发票四流逐笔勾对机制，"
        f"做到单笔业务全程可追溯。"
    ),
    "adv5": lambda s: (
        "以本次大数据审计为契机，统一贸易数据标准与业务流程口径，"
        "将异常维度模型嵌入日常监控，实现由事后审计向事中预警转变。"
    ),
    "adv6": lambda s: (
        "建议将贸易业务质量指标纳入绩效考核，"
        "压降高风险低毛利业务，防范虚假贸易与融资性贸易风险。"
    ),
}

IDX_CN = {"b1": "一", "b2": "二", "b3": "三"}
BUCKET_HEADER = {
    "b1": "（一）与制度准则要求不一致",
    "b2": "（二）内控存在缺陷",
    "b3": "（三）内控执行层面问题",
}


# ============================================================
# 报告生成
# ============================================================

def build_word_report(db: Session) -> tuple[bytes, str, int]:
    """基于模板.docx 生成专项审计报告。返回 (内容字节, 文件名, 异常笔数)。"""
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"审计报告模板不存在：{TEMPLATE_PATH}")

    s = _Stats(db)

    doc = Document(str(TEMPLATE_PATH))

    major = ""      # 一 / 二 / 三
    minor = ""      # b1/b2/b3/reminder/dedup/adv1..adv6
    bucket_by_key = {b["key"]: b for b in s.buckets}
    spec_by_key = {b["key"]: b for b in PROBLEM_BUCKETS}

    for p in doc.paragraphs:
        t = p.text.strip()
        if not t:
            continue

        # ---- 标题与抬头 ----
        if t == "关于***":
            set_paragraph_text(p, f"关于{ORG_NAME}重点贸易业务")
            continue
        if t == "***：":
            set_paragraph_text(p, f"{REPORT_RECIPIENT}：")
            continue
        if t.startswith("根据") and "工作要求" in t:
            set_paragraph_text(p, _main_paragraph(s))
            continue

        # ---- 一级章节 ----
        if t.startswith("一、"):
            major, minor = "一", ""
            continue
        if t.startswith("二、"):
            major, minor = "二", ""
            continue
        if t.startswith("三、"):
            major, minor = "三", ""
            continue

        if t.startswith("审计认为"):
            set_paragraph_text(p, _conclusion(s))
            continue

        # ---- 二级条目 ----
        if major == "二":
            if t.startswith("（一）"):
                minor = "b1"
                set_paragraph_text(p, _bucket_line("一", spec_by_key["b1"], bucket_by_key["b1"], s))
                continue
            if t.startswith("（二）"):
                minor = "b2"
                set_paragraph_text(p, _bucket_line("二", spec_by_key["b2"], bucket_by_key["b2"], s))
                continue
            if t.startswith("（三）"):
                minor = "b3"
                set_paragraph_text(p, _bucket_line("三", spec_by_key["b3"], bucket_by_key["b3"], s))
                continue
            if t.startswith("（四）"):
                minor = "reminder"
                continue
            if t.startswith("（五）"):
                minor = "dedup"
                continue
        elif major == "三":
            matched = False
            for i in range(1, 7):
                cn = "一二三四五六"[i - 1]
                if t.startswith(f"（{cn}）"):
                    minor = f"adv{i}"
                    matched = True
                    break
            if matched:
                continue

        # ---- 占位正文 ----
        if t == "***" or set(t) == {"*"}:
            if minor in ("b1", "b2", "b3"):
                set_paragraph_text(p, _bucket_detail(bucket_by_key[minor], s))
            elif minor == "reminder":
                set_paragraph_text(p, _reminder(s))
            elif minor == "dedup":
                set_paragraph_text(p, DEDUP_NOTE)
            elif minor in ADVICE_FILLS:
                set_paragraph_text(p, ADVICE_FILLS[minor](s))
            continue

    # ---- 序列化 ----
    buf = io.BytesIO()
    doc.save(buf)
    content = buf.getvalue()

    filename = f"专项审计报告_{datetime.now():%Y%m%d_%H%M%S}.docx"

    db.add(AuditLog(
        actor="system",
        action="report_export",
        target="report:word",
        detail=json.dumps({
            "filename": filename,
            "contract_count": s.contract_count,
            "hit_count": s.hit_count,
            "risk_distribution": {
                k: len(v) for k, v in s.risk_txids.items()
            },
            "file_size": len(content),
        }, ensure_ascii=False),
    ))
    db.commit()

    return content, filename, s.hit_count
