/**
 * src/api/import.ts
 * 数据导入 API：模板下载 + 文件上传（Excel / CSV）。
 * 后端契约见 PROJECT_CONTEXT.md §6.2 / backend/app/routers/import_router.py
 */
import type { AxiosResponse } from 'axios'

import { request } from './request'
import { parseFilename, timestampName } from '@/utils/download'

export type DataType = 'contract' | 'customs' | 'logistics' | 'payment' | 'invoice' | 'approval'

export interface ImportErrorItem {
  row_num: number
  field: string
  reason: string
}

export interface ImportResultData {
  data_type: string
  db_table: string
  file_name: string
  row_count: number
  success_count: number
  error_count: number
  errors: ImportErrorItem[]
  skipped: number
  import_task_id?: number | null
  audit_log_id?: number | null
}

export interface DownloadFile {
  blob: Blob
  filename: string
}

export interface ClearDataResult {
  data_type: string
  db_table: string
  deleted_rows: number
  deleted_anomalies: number
}

/** 上传数据文件（xlsx / xls / csv）：POST /import/{data_type}（multipart，勿手写 Content-Type） */
export async function uploadExcel(
  dataType: DataType,
  file: File,
  skipHeader = 0,
): Promise<ImportResultData> {
  const form = new FormData()
  form.append('file', file)
  if (skipHeader) form.append('skip_header', String(skipHeader))

  const data = await request.post(`/import/${dataType}`, form, {
    timeout: 120_000,
  })
  return data as unknown as ImportResultData
}

/** 下载模板：GET /import/template/{data_type}（文件流） */
export async function downloadTemplate(dataType: DataType): Promise<DownloadFile> {
  const resp = await request.get<Blob, AxiosResponse<Blob>>(`/import/template/${dataType}`, {
    responseType: 'blob',
    timeout: 60_000,
  })
  return {
    blob: resp.data,
    filename: parseFilename(
      resp.headers['content-disposition'],
      timestampName(`${dataType}_template`),
    ),
  }
}

/** 清空某类数据：DELETE /import/{data_type}（合同会连带清理其异常记录） */
export async function clearData(dataType: DataType): Promise<ClearDataResult> {
  const data = await request.delete(`/import/${dataType}`)
  return data as unknown as ClearDataResult
}
