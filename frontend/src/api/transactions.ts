/**
 * src/api/transactions.ts
 * 交易查询 API（GET /transactions）
 * 后端契约见 app/schemas/transaction_schema.py
 */
import { request } from './request'

export interface TransactionListItem {
  id: number
  contract_no: string
  transaction_id?: string | null
  customer_name: string
  amount: number
  currency: string
  contract_date?: string | null
  approval_status: string
  anomaly_count: number
  is_abnormal: boolean
}

export interface TransactionListData {
  items: TransactionListItem[]
  total: number
  page: number
  page_size: number
}

export interface TransactionListParams {
  page?: number
  page_size?: number
  keyword?: string
}

/** GET /transactions（分页 + 合同号/交易单号模糊搜索） */
export async function listTransactions(
  params: TransactionListParams,
): Promise<TransactionListData> {
  const data = await request.get('/transactions', { params })
  return data as unknown as TransactionListData
}

export interface DeleteTransactionResult {
  id: number
  contract_no: string
  transaction_id?: string | null
  deleted_anomalies: number
}

/** DELETE /transactions/{id}（同步清理该交易的异常记录） */
export async function deleteTransaction(id: number): Promise<DeleteTransactionResult> {
  const data = await request.delete(`/transactions/${id}`)
  return data as unknown as DeleteTransactionResult
}

// ---------- 穿透核查 ----------

export interface TransactionAnomalyItem {
  id: number
  rule_id: number
  rule_code: string
  rule_name: string
  category: string
  risk_level: 'HIGH' | 'MEDIUM' | 'LOW'
  status: string
  summary?: string | null
  created_at?: string | null
}

export interface TransactionAnomalyListData {
  items: TransactionAnomalyItem[]
  total: number
}

/** GET /transactions/{id}/exceptions —— 该交易关联的全部异常 */
export async function getTransactionExceptions(
  id: number,
): Promise<TransactionAnomalyListData> {
  const data = await request.get(`/transactions/${id}/exceptions`)
  return data as unknown as TransactionAnomalyListData
}

export interface TransactionContractInfo {
  id: number
  contract_no: string
  transaction_id?: string | null
  contract_date: string
  customer_name: string
  customer_country?: string | null
  supplier_name: string
  supplier_country?: string | null
  amount: number
  currency: string
  product_desc?: string | null
  approval_status: string
  created_at?: string | null
}

export interface TransactionDeclaration {
  id: number
  declaration_no: string
  transaction_id?: string | null
  contract_no?: string | null
  customs_date: string
  trade_country?: string | null
  customs_currency: string
  declaration_amount: number
  direction?: string | null
}

export interface TransactionLogistics {
  id: number
  transaction_id?: string | null
  shipment_no?: string | null
  origin_port: string
  dest_port: string
  ship_date?: string | null
  arrival_date?: string | null
  transport_mode?: string | null
}

export interface TransactionPayment {
  id: number
  transaction_id?: string | null
  contract_no?: string | null
  payment_no: string
  payment_date: string
  direction: 'pay' | 'receive' | string
  payer_name: string
  payee_name: string
  amount: number
  currency: string
  payment_method?: string | null
}

export interface TransactionInvoice {
  id: number
  invoice_no: string
  transaction_id?: string | null
  issue_date?: string | null
  issuer_name?: string | null
  receiver_name?: string | null
  amount: number
  tax_amount?: number | null
  total_amount: number
}

export interface TransactionApproval {
  id: number
  transaction_id?: string | null
  contract_no?: string | null
  approval_type?: string | null
  approver?: string | null
  approve_date?: string | null
  decision?: string | null
  remark?: string | null
}

export interface TransactionDetailsData {
  contract: TransactionContractInfo
  declarations: TransactionDeclaration[]
  logistics: TransactionLogistics[]
  payments: TransactionPayment[]
  invoices: TransactionInvoice[]
  approvals: TransactionApproval[]
  anomaly_count: number
}

/** GET /transactions/{id}/details —— 交易全貌（合同 + 五类原始单据） */
export async function getTransactionDetails(id: number): Promise<TransactionDetailsData> {
  const data = await request.get(`/transactions/${id}/details`)
  return data as unknown as TransactionDetailsData
}
