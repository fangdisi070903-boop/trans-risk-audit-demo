/**
 * src/constants/enums.ts
 * 异常 / 规则相关的展示枚举与文案映射，供多个页面复用。
 */
import type { ExceptionStatus, RiskLevel } from '@/api/exceptions'

export type TagType = 'success' | 'warning' | 'info' | 'danger'

export interface StatusOption {
  value: ExceptionStatus
  label: string
  tag: TagType
}

export const STATUS_OPTIONS: StatusOption[] = [
  { value: 'pending', label: '待核查', tag: 'warning' },
  { value: 'verified', label: '确认异常', tag: 'danger' },
  { value: 'false_positive', label: '误报', tag: 'info' },
  { value: 'closed', label: '已整改', tag: 'success' },
]

export const RISK_LABELS: Record<RiskLevel, string> = {
  HIGH: '高风险',
  MEDIUM: '中风险',
  LOW: '低风险',
}

export const RISK_TAGS: Record<RiskLevel, TagType> = {
  HIGH: 'danger',
  MEDIUM: 'warning',
  LOW: 'info',
}

/** 六类固定检测维度（顺序即柱状图横轴顺序） */
export const CATEGORY_META: { key: string; label: string }[] = [
  { key: 'DOC_CHECK', label: '单证勾稽' },
  { key: 'TIME_CHECK', label: '时序校验' },
  { key: 'LOOP_CHECK', label: '路径闭环' },
  { key: 'COUNTERPARTY', label: '对手方画像' },
  { key: 'PROFIT', label: '收益结构' },
  { key: 'TRACE', label: '留痕核验' },
]

/** 常见阈值键的中文说明；未知键原样展示 */
export const THRESHOLD_LABELS: Record<string, string> = {
  gross_margin_pct: '毛利率阈值',
  min_gap_days: '最短收付间隔（天）',
  max_gap_days: '最长收付间隔（天）',
  threshold_pct: '集中度阈值（%）',
  top_n: '统计客户数',
  same_port: '同港口即异常',
  run_payment_loop: '校验资金闭环',
}

export const riskLabelOf = (level: string): string =>
  RISK_LABELS[level as RiskLevel] ?? level

export const riskTagOf = (level: string): TagType =>
  RISK_TAGS[level as RiskLevel] ?? 'info'

export const statusTagOf = (status: string): TagType =>
  STATUS_OPTIONS.find((o) => o.value === status)?.tag ?? 'info'

export function formatBool(value: unknown): string {
  if (typeof value === 'boolean') return value ? '开启' : '关闭'
  return String(value)
}
