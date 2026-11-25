"""
app/routers/report_router.py
============================
报告导出路由（对齐 PROJECT_CONTEXT.md §6.6「导出 Excel」）。

  GET /api/v1/report/export
      按当前筛选条件（batch_id / rule_id / risk_level / status / 时间范围）
      导出审计报告 Excel，返回文件流；文件名带时间戳。
"""
import io

from datetime import date
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.exception_service import ExceptionValidationError
from app.services.report_service import build_exception_report
from app.services.report_word_service import build_word_report

router = APIRouter(prefix="/report", tags=["report"])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _err(status_code: int, code: int, msg: str) -> JSONResponse:
    """统一失败响应：code / message / data（msg 兼容既有前端）。"""
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "message": msg, "msg": msg, "data": None},
    )


@router.get(
    "/export",
    summary="导出审计报告 Excel",
    response_class=StreamingResponse,
    responses={
        200: {"content": {XLSX_MEDIA_TYPE: {}}, "description": "Excel 文件流"},
        400: {"description": "筛选参数非法（code=4003）"},
    },
)
def export_exceptions(
    batch_id: Optional[int] = Query(default=None, description="检测任务 ID"),
    rule_id: Optional[int] = Query(default=None, description="规则编号（1~12）"),
    risk_level: Optional[str] = Query(default=None, description="风险等级：HIGH / MEDIUM / LOW"),
    status: Optional[str] = Query(default=None, description="处置状态：待核查 / 确认异常 / 误报 / 已整改（也接受英文代码）"),
    date_from: Optional[date] = Query(default=None, description="命中时间起（按 anomaly.created_at）"),
    date_to: Optional[date] = Query(default=None, description="命中时间止（按 anomaly.created_at）"),
    db: Session = Depends(get_db),
):
    """GET /api/v1/report/export —— 导出审计报告 Excel（含汇总 + 明细）。"""
    try:
        content, filename, total = build_exception_report(
            db,
            batch_id=batch_id,
            rule_id=rule_id,
            risk_level=risk_level,
            status=status,
            date_from=date_from,
            date_to=date_to,
        )
    except ExceptionValidationError as e:
        db.rollback()
        return _err(400, e.code, str(e))

    # 中文文件名按 RFC 5987 编码，同时保留 ASCII 兜底名
    timestamp = filename.removeprefix("交易风控审计报告_").removesuffix(".xlsx")
    ascii_name = f"exception_report_{timestamp}.xlsx"
    disposition = (
        f'attachment; filename="{ascii_name}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )

    return StreamingResponse(
        io.BytesIO(content),
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": disposition,
            "Content-Length": str(len(content)),
            "X-Export-Total": str(total),
        },
    )


@router.get(
    "/export/word",
    summary="导出专项审计报告 Word（基于根目录模板.docx）",
    response_class=StreamingResponse,
    responses={
        200: {"content": {DOCX_MEDIA_TYPE: {}}, "description": "Word 文件流"},
        500: {"description": "模板文件缺失（code=5000）"},
    },
)
def export_word_report(db: Session = Depends(get_db)):
    """GET /api/v1/report/export/word —— 填充模板.docx 生成专项审计报告。"""
    try:
        content, filename, total = build_word_report(db)
    except FileNotFoundError as e:
        return _err(500, 5000, str(e))

    timestamp = filename.removeprefix("专项审计报告_").removesuffix(".docx")
    ascii_name = f"audit_report_{timestamp}.docx"
    disposition = (
        f'attachment; filename="{ascii_name}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )

    return StreamingResponse(
        io.BytesIO(content),
        media_type=DOCX_MEDIA_TYPE,
        headers={
            "Content-Disposition": disposition,
            "Content-Length": str(len(content)),
            "X-Export-Total": str(total),
        },
    )
