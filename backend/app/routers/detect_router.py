"""
app/routers/detect_router.py
============================
检测执行路由。严格对齐 PROJECT_CONTEXT.md §6.5（阶段 3）。
"""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.detect_schema import DetectRequest, DetectResponse
from app.services.detection_service import DetectionFailedError, run_detection
from app.services.rule_service import RuleNotFoundError, RuleValidationError

router = APIRouter(tags=["detect"])


def _err(status_code: int, code: int, msg: str) -> JSONResponse:
    """统一失败响应（§6.1）。"""
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "data": None, "msg": msg},
    )


@router.post("/detect", response_model=DetectResponse)
def detect(payload: DetectRequest, db: Session = Depends(get_db)):
    """
    POST /api/v1/detect
    创建检测任务 → 逐条规则执行 → 命中写入 anomaly / anomaly_evidence。
    返回：任务ID、命中总数、各规则命中数。
    """
    try:
        data = run_detection(
            db,
            date_from=payload.date_from,
            date_to=payload.date_to,
            rule_ids=payload.rule_ids,
        )
    except RuleNotFoundError as e:
        db.rollback()
        return _err(404, 4001, str(e))
    except RuleValidationError as e:
        db.rollback()
        return _err(400, e.code, str(e))
    except DetectionFailedError as e:
        return _err(500, 5001, str(e))

    return DetectResponse(code=0, data=data, msg="ok")
