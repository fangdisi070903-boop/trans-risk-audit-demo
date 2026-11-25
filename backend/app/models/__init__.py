"""
app/models/__init__.py
=====================
集中 import 所有 ORM 模型，供 database.py 触发 Base.metadata 收集。
新增模型后别忘了加进来，否则 create_all 不会建那张表。
"""
from app.models.contract           import Contract              # noqa: F401
from app.models.declaration        import Declaration         # noqa: F401
from app.models.logistics          import Logistics           # noqa: F401
from app.models.payment            import Payment             # noqa: F401
from app.models.invoice            import Invoice             # noqa: F401
from app.models.approval           import ApprovalRecord     # noqa: F401
from app.models.rule_def           import RuleDef             # noqa: F401
from app.models.detection_batch    import DetectionBatch      # noqa: F401
from app.models.anomaly            import Anomaly             # noqa: F401
from app.models.anomaly_evidence   import AnomalyEvidence     # noqa: F401
from app.models.import_task        import ImportTask          # noqa: F401
from app.models.transaction_master  import TransactionMaster   # noqa: F401
from app.models.user               import User                # noqa: F401
from app.models.audit_log          import AuditLog            # noqa: F401
