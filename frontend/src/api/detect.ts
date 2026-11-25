/**
 * src/api/detect.ts
 * 检测执行 API：POST /detect（复用既有接口，无新增后端接口）。
 * 后端契约见 backend/app/schemas/detect_schema.py
 */
import { request } from './request'

export interface DetectRequestPayload {
  date_from: string
  date_to: string
  rule_ids?: number[]
}

export interface RuleHitStat {
  rule_id: number
  rule_code: string
  rule_name: string
  hit_count: number
}

export interface SkippedRule {
  rule_id: number
  reason: string
}

export interface DetectResultData {
  batch_id: number
  status: string
  date_from: string
  date_to: string
  total_hits: number
  rule_hit_counts: RuleHitStat[]
  transaction_count: number
  skipped_rules: SkippedRule[]
  duration_ms: number
  started_at?: string | null
  finished_at?: string | null
}

/** POST /detect —— 创建检测任务并执行全部已启用规则 */
export async function runDetection(payload: DetectRequestPayload): Promise<DetectResultData> {
  const data = await request.post('/detect', payload, { timeout: 300_000 })
  return data as unknown as DetectResultData
}
