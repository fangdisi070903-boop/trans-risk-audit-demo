"""
app/routers/import_router.py
============================
Excel 导入路由：2 个端点。
严格对齐 PROJECT_CONTEXT.md §6.2。
"""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.import_service import clear_data_type, do_import, generate_template
from app.schemas.import_schema import ImportResultResponse

router = APIRouter(prefix="/import", tags=["import"])


# ---------- 支持的 data_type 白名单（和 DATA_TYPE_TO_MODEL 保持一致） ----------
VALID_DATA_TYPES = {"contract", "customs", "logistics", "payment", "invoice", "approval"}


@router.post(
    "/{data_type}",
    response_model=ImportResultResponse,
    response_model_exclude_none=True,
)
async def import_excel(
    data_type: str,
    file: UploadFile = File(...),
    skip_header: int = Form(0),
    db: Session = Depends(get_db),
):
    """
    上传 Excel → 解析 → 校验 → 入库 + audit_log。
    - data_type 支持：contract | customs | logistics | payment | invoice | approval
    - 注意：FormData 上传时 **不要手动指定 Content-Type**，让浏览器生成 multipart boundary。
    """
    data_type = data_type.lower().strip()
    if data_type not in VALID_DATA_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"data_type 非法：{data_type}；允许值：{sorted(VALID_DATA_TYPES)}",
        )

    # 扩展名过滤
    fn = file.filename or ""
    ext = fn.lower().split(".")[-1]
    if ext not in ("xlsx", "xls", "csv"):
        raise HTTPException(
            status_code=400, detail=f"仅支持 .xlsx/.xls/.csv 文件，收到：.{ext}"
        )

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="文件为空")

    try:
        result = do_import(
            db=db,
            data_type=data_type,
            file_bytes=file_bytes,
            file_name=fn,
            skip_header=bool(skip_header),
        )
    except KeyError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        # openpyxl 解析失败 / 未知错误 → 500
        raise HTTPException(status_code=500, detail=f"导入失败：{e}")

    return ImportResultResponse(code=0, data=result, msg="ok")


@router.get("/template/{data_type}")
async def download_template(data_type: str):
    """下载 openpyxl 动态生成的 Excel 模板（带示例行）。"""
    data_type = data_type.lower().strip()
    if data_type not in VALID_DATA_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"data_type 非法：{data_type}；允许值：{sorted(VALID_DATA_TYPES)}",
        )

    try:
        buf, filename = generate_template(data_type)
    except KeyError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return StreamingResponse(
        iter([buf]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


@router.delete("/{data_type}")
def clear_data(data_type: str, db: Session = Depends(get_db)):
    """DELETE /import/{data_type} —— 清空该类型业务表（合同会连带清理其异常记录）。"""
    data_type = data_type.lower().strip()
    if data_type not in VALID_DATA_TYPES:
        return JSONResponse(
            status_code=400,
            content={
                "code": 4003,
                "message": f"data_type 非法：{data_type}；允许值：{sorted(VALID_DATA_TYPES)}",
                "msg": f"data_type 非法：{data_type}；允许值：{sorted(VALID_DATA_TYPES)}",
                "data": None,
            },
        )

    result = clear_data_type(db, data_type)
    return {"code": 0, "message": "ok", "msg": "ok", "data": result}
