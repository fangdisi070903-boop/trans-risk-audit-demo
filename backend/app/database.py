"""
app/database.py
===============
SQLAlchemy 全局连接：engine / SessionLocal / Base。
所有 models 必须 import 到这里，保证 Base.metadata 收集到它们，
main.py 里 create_all 才能正确建表。
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# ---------- Engine ----------
# pool_pre_ping=True：连接被 PostgreSQL 断开（空闲超时）时自动重连
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)

# ---------- Session ----------
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


# ---------- Base ----------
class Base(DeclarativeBase):
    """所有 ORM 模型的公共基类。"""
    pass


# ---------- DB 依赖（FastAPI DI） ----------
def get_db():
    """FastAPI 路由里用 `db: Session = Depends(get_db)` 注入。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------- 触发 Base.metadata 收集所有模型 ----------
# main.py 在 create_all 前 import 这里，确保所有 model 被加载
from app.models import contract, declaration, logistics, payment, invoice, \
    approval, rule_def, detection_batch, anomaly, anomaly_evidence, \
    import_task, transaction_master, user, audit_log   # noqa: E402,F401
