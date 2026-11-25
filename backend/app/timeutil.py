"""
app/timeutil.py
===============
统一时区口径：数据库统一存 UTC（naive datetime），对外输出与筛选按本地时区（Asia/Shanghai）。
避免接口返回 UTC、导出 Excel 用本地时间导致的两套时间标准。
"""
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

LOCAL_TZ = timezone(timedelta(hours=8))  # Asia/Shanghai，无夏令时


def to_local(dt: Optional[datetime]) -> Optional[datetime]:
    """UTC（naive 视为 UTC）→ 本地时间（naive）。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(LOCAL_TZ).replace(tzinfo=None)


def format_local(dt: Optional[datetime], fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """UTC datetime → 本地格式化字符串；None → 空串。"""
    local = to_local(dt)
    return local.strftime(fmt) if local else ""


def local_day_start_utc(d: date) -> datetime:
    """本地日期 00:00:00 → UTC naive，用于 created_at 下界。"""
    start = datetime.combine(d, time.min).replace(tzinfo=LOCAL_TZ)
    return start.astimezone(timezone.utc).replace(tzinfo=None)


def local_day_end_utc(d: date) -> datetime:
    """本地日期 23:59:59.999999 → UTC naive，用于 created_at 上界。"""
    end = datetime.combine(d, time.max).replace(tzinfo=LOCAL_TZ)
    return end.astimezone(timezone.utc).replace(tzinfo=None)
