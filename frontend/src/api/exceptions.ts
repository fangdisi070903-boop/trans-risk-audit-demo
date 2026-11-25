/**
 * src/api/exceptions.ts
 * 异常查询 API：列表 / 详情 / 处置状态 / Excel 导出。
 * 后端契约见 PROJECT_CONTEXT.md §6.6 / §14.2
 */
import type { AxiosResponse } from 'axios'

import { request } from './request'
import { parseFilename, timestampName } from '@/utils/download'

export type RiskLevel = 'HIGH' | 'MEDIUM' | 'LOW'
export type ExceptionStatus = 'pending' | 'verified' | 'false_positive' | 'closed'

export interface ExceptionListItem {
  id: number
  batch_id: number
  transaction_id: string
  rule_id: number
  rule_code: string
  rule_name: string
  category: string
  category_label: string
  risk_level: RiskLevel
  status: ExceptionStatus
  status_label: string
  summary: string
  assignee?: string | null
  resolved_at?: string | null
  remark?: string | null
  created_at: string
  evidence_count: number
}

export interface ExceptionListData {
  items: ExceptionListItem[]
  total: number
  page: number
  page_size: number
}

export interface ExceptionListParams {
  page?: number
  page_size?: number
  batch_id?: number
  rule_id?: number
  risk_level?: RiskLevel
  status?: ExceptionStatus
  date_from?: string
  date_to?: string
}

export interface ExceptionEvidenceItem {
  id: number
  source_table: string
  source_id: number
  source_no?: string | null
  field_name?: string | null
  field_value?: unknown
  is_abnormal?: boolean | null
  description?: string | null
}

export type DocumentRecord = Record<string, unknown>

export interface RelatedDocuments {
  contracts: DocumentRecord[]
  declarations: DocumentRecord[]
  logistics: DocumentRecord[]
  payments: DocumentRecord[]
  invoices: DocumentRecord[]
  approvals: DocumentRecord[]
}

export interface DispositionRecord {
  log_id: number
  actor?: string | null
  from_status: string
  from_status_label: string
  to_status: string
  to_status_label: string
  assignee?: string | null
  remark?: string | null
  created_at?: string | null
}

export interface ExceptionDetailData {
  id: number
  batch_id: number
  transaction_id: string
  rule: {
    rule_id: number
    rule_code: string
    rule_name: string
    category: string
    category_label: string
    risk_level: RiskLevel
    threshold_json: Record<string, unknown>
    enabled: boolean
    suggestion?: string | null
  }
  rule_id: number
  rule_code: string
  rule_name: string
  category: string
  category_label: string
  risk_level: RiskLevel
  status: ExceptionStatus
  status_label: string
  summary?: string | null
  suggestion?: string | null
  assignee?: string | null
  resolved_at?: string | null
  remark?: string | null
  created_at?: string | null
  evidence: ExceptionEvidenceItem[]
  related_documents: RelatedDocuments
  disposition_records: DispositionRecord[]
}

export interface StatusPatchPayload {
  status: ExceptionStatus
  assignee?: string
  remark?: string
}

export interface StatusPatchData {
  id: number
  previous_status: ExceptionStatus | null
  status: ExceptionStatus
  status_label: string
  assignee?: string | null
  remark?: string | null
  resolved_at?: string | null
  changed: boolean
}

export interface DownloadFile {
  blob: Blob
  filename: string
}

/** GET /exceptions（分页 + 筛选） */
export async function listExceptions(params: ExceptionListParams): Promise<ExceptionListData> {
  const data = await request.get('/exceptions', { params })
  return data as unknown as ExceptionListData
}

/** GET /exceptions/{id} */
export async function getException(id: number | string): Promise<ExceptionDetailData> {
  const data = await request.get(`/exceptions/${id}`)
  return data as unknown as ExceptionDetailData
}

/** PATCH /exceptions/{id}/status */
export async function updateExceptionStatus(
  id: number,
  payload: StatusPatchPayload,
): Promise<StatusPatchData> {
  const data = await request.patch(`/exceptions/${id}/status`, payload)
  return data as unknown as StatusPatchData
}

export interface DeleteExceptionData {
  id: number
  transaction_id: string
  deleted_evidence: number
}

/** DELETE /exceptions/{id}（彻底删除异常及其证据） */
export async function deleteException(id: number): Promise<DeleteExceptionData> {
  const data = await request.delete(`/exceptions/${id}`)
  return data as unknown as DeleteExceptionData
}

/** GET /report/export（文件流，筛选口径与列表一致） */
export async function exportExceptions(params: ExceptionListParams): Promise<DownloadFile> {
  const { page, page_size, ...filters } = params
  const resp = await request.get<Blob, AxiosResponse<Blob>>('/report/export', {
    params: filters,
    responseType: 'blob',
    timeout: 120_000,
  })
  return {
    blob: resp.data,
    filename: parseFilename(
      resp.headers['content-disposition'],
      timestampName('异常清单'),
    ),
  }
}

/** GET /report/export/word（基于模板.docx 的专项审计报告，Word 格式） */
export async function exportAuditReportWord(): Promise<DownloadFile> {
  const resp = await request.get<Blob, AxiosResponse<Blob>>('/report/export/word', {
    responseType: 'blob',
    timeout: 120_000,
  })
  return {
    blob: resp.data,
    filename: parseFilename(
      resp.headers['content-disposition'],
      timestampName('专项审计报告', 'docx'),
    ),
  }
}
