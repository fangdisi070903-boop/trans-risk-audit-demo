"""
app/schemas/transaction_schema.py
=================================
交易查询模块的 Pydantic 契约（GET /api/v1/transactions）。

口径
  - 以合同（contract）为台账主表，展示合同基本信息
  - anomaly_count：按 contract.transaction_id 关联 anomaly 表统计命中条数
  - 统一响应：code / message / msg / data（msg 兼容既有前端）
"""
from datetime import date, datetime

from typing import Optional
from pydantic import BaseModel, Field, field_serializer

from app.timeutil import to_local


class TransactionListItem(BaseModel):
    """台账一行：合同基本信息 + 关联异常数。"""
    id: int = Field(description="合同表主键")
    contract_no: str = Field(description="合同号")
    transaction_id: Optional[str] = Field(default=None, description="交易单号")
    customer_name: str = Field(description="客户名称")
    amount: float = Field(description="合同金额")
    currency: str = Field(description="币种")
    contract_date: Optional[date] = Field(default=None, description="签订日期")
    approval_status: str = Field(default="approved", description="合同审批状态")
    anomaly_count: int = Field(default=0, description="关联异常条数")
    is_abnormal: bool = Field(default=False, description="是否存在关联异常")


class TransactionListData(BaseModel):
    items: list[TransactionListItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


class TransactionListResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    msg: str = "ok"
    data: Optional[TransactionListData] = None


# ============================================================
# 穿透核查：关联异常 / 原始单据全貌
# ============================================================

class TransactionAnomalyItem(BaseModel):
    """交易关联的一条异常。"""
    id: int
    rule_id: int
    rule_code: str
    rule_name: str
    category: str
    risk_level: str
    status: str
    summary: Optional[str] = None
    created_at: Optional[datetime] = None

    @field_serializer("created_at")
    def _serialize_local_dt(self, value: Optional[datetime]) -> Optional[str]:
        local = to_local(value)
        return local.isoformat() if local else None


class TransactionAnomalyListData(BaseModel):
    items: list[TransactionAnomalyItem] = Field(default_factory=list)
    total: int = 0


class TransactionAnomalyListResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    msg: str = "ok"
    data: Optional[TransactionAnomalyListData] = None


class ContractInfo(BaseModel):
    id: int
    contract_no: str
    transaction_id: Optional[str] = None
    contract_date: date
    customer_name: str
    customer_country: Optional[str] = None
    supplier_name: str
    supplier_country: Optional[str] = None
    amount: float
    currency: str
    product_desc: Optional[str] = None
    approval_status: str
    created_at: Optional[datetime] = None

    @field_serializer("created_at")
    def _serialize_local_dt(self, value: Optional[datetime]) -> Optional[str]:
        local = to_local(value)
        return local.isoformat() if local else None


class DeclarationInfo(BaseModel):
    id: int
    declaration_no: str
    transaction_id: Optional[str] = None
    contract_no: Optional[str] = None
    customs_date: date
    trade_country: Optional[str] = None
    customs_currency: str
    declaration_amount: float
    direction: Optional[str] = None


class LogisticsInfo(BaseModel):
    id: int
    transaction_id: Optional[str] = None
    shipment_no: Optional[str] = None
    origin_port: str
    dest_port: str
    ship_date: Optional[date] = None
    arrival_date: Optional[date] = None
    transport_mode: Optional[str] = None


class PaymentInfo(BaseModel):
    id: int
    transaction_id: Optional[str] = None
    contract_no: Optional[str] = None
    payment_no: str
    payment_date: date
    direction: str
    payer_name: str
    payee_name: str
    amount: float
    currency: str
    payment_method: Optional[str] = None


class InvoiceInfo(BaseModel):
    id: int
    invoice_no: str
    transaction_id: Optional[str] = None
    issue_date: Optional[date] = None
    issuer_name: Optional[str] = None
    receiver_name: Optional[str] = None
    amount: float
    tax_amount: Optional[float] = None
    total_amount: float


class ApprovalInfo(BaseModel):
    id: int
    transaction_id: Optional[str] = None
    contract_no: Optional[str] = None
    approval_type: Optional[str] = None
    approver: Optional[str] = None
    approve_date: Optional[date] = None
    decision: Optional[str] = None
    remark: Optional[str] = None


class TransactionDetailsData(BaseModel):
    """交易全貌：合同 + 报关 / 物流 / 资金 / 发票 / 审批 + 关联异常数。"""
    contract: ContractInfo
    declarations: list[DeclarationInfo] = Field(default_factory=list)
    logistics: list[LogisticsInfo] = Field(default_factory=list)
    payments: list[PaymentInfo] = Field(default_factory=list)
    invoices: list[InvoiceInfo] = Field(default_factory=list)
    approvals: list[ApprovalInfo] = Field(default_factory=list)
    anomaly_count: int = 0


class TransactionDetailsResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    msg: str = "ok"
    data: Optional[TransactionDetailsData] = None
