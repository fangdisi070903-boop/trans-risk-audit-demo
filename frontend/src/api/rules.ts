/**
 * src/api/rules.ts
 * 规则配置 API（列表）—— 供异常筛选下拉使用。
 * 后端契约见 PROJECT_CONTEXT.md §6.4 / backend/app/routers/rule_router.py
 */
import { request } from './request'

export interface RuleItem {
  id: number
  rule_code: string
  rule_name: string
  category: string
  category_label: string
  risk_level: 'HIGH' | 'MEDIUM' | 'LOW'
  threshold_json: Record<string, unknown>
  enabled: boolean
  description?: string | null
  suggestion?: string | null
  handler_class: string
  created_at?: string | null
}

export interface RuleListParams {
  category?: string
  enabled?: boolean
  risk_level?: string
}

export interface RulePatchPayload {
  enabled?: boolean
  threshold_json?: Record<string, unknown>
  risk_level?: 'HIGH' | 'MEDIUM' | 'LOW'
  suggestion?: string
}

/** GET /rules → items[] */
export async function listRules(params: RuleListParams = {}): Promise<RuleItem[]> {
  const data = await request.get('/rules', { params })
  return ((data as unknown as { items: RuleItem[] })?.items) ?? []
}

/** PATCH /rules/{id}（threshold_json 为合并语义） */
export async function updateRule(id: number, payload: RulePatchPayload): Promise<RuleItem> {
  const data = await request.patch(`/rules/${id}`, payload)
  return data as unknown as RuleItem
}
