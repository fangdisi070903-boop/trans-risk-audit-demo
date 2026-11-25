<!--
  src/views/ExceptionDetail.vue
  异常详情页 /exceptions/:id
  ------------------------------------------------------------
  1) 顶部风险摘要：规则名称 / 风险等级 / 处置状态 / 业务对象
  2) 命中说明：命中描述 / 判断逻辑 / 阈值
  3) 证据字段对比：命中字段红色高亮
  4) 关联单据：合同 / 报关 / 物流 / 资金 / 发票 / 审批
  5) 建议核查动作
  6) 处置操作：状态下拉 + 处置人 + 备注 + 提交（PATCH /exceptions/{id}/status）
  7) 处置记录时间线（来自 audit_log）
  数据来源：GET /api/v1/exceptions/{id}
-->
<template>
  <div v-loading="loading && !!detail" class="detail-page">
    <!-- 初始加载骨架 -->
    <el-skeleton v-if="loading && !detail && !notFound" :rows="10" animated class="skeleton" />

    <!-- 记录不存在 -->
    <el-result
      v-else-if="notFound"
      icon="warning"
      title="异常记录不存在"
      sub-title="该异常可能已被清理，或链接中的 ID 不正确"
    >
      <template #extra>
        <el-button type="primary" @click="goBack">返回异常清单</el-button>
      </template>
    </el-result>

    <template v-else-if="detail">
      <!-- ========== 1. 顶部风险摘要 ========== -->
      <el-card shadow="never" class="card summary-card">
        <div class="summary-head">
          <div class="summary-main">
            <el-button link :icon="ArrowLeft" class="back" @click="goBack">返回异常清单</el-button>
            <div class="title-row">
              <h2>{{ detail.rule_name }}</h2>
              <el-tag :type="riskTag(detail.risk_level)" effect="dark">
                {{ riskLabel(detail.risk_level) }}
              </el-tag>
              <el-tag :type="statusTag(detail.status)" effect="plain">
                {{ detail.status_label }}
              </el-tag>
            </div>
            <div class="sub">
              异常ID #{{ detail.id }} · 规则 {{ detail.rule_code }} · 任务 #{{ detail.batch_id }}
            </div>
          </div>

          <div class="object-box">
            <div class="object-label">业务对象（交易号）</div>
            <div class="object-value">{{ detail.transaction_id }}</div>
          </div>
        </div>

        <el-descriptions :column="descColumns" border class="summary-desc">
          <el-descriptions-item label="所属维度">
            {{ detail.category_label }}（{{ detail.category }}）
          </el-descriptions-item>
          <el-descriptions-item label="规则状态">
            <el-tag size="small" :type="detail.rule.enabled ? 'success' : 'info'">
              {{ detail.rule.enabled ? '启用' : '停用' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="命中时间">
            {{ formatDateTime(detail.created_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="处置人">{{ detail.assignee || '-' }}</el-descriptions-item>
          <el-descriptions-item label="处置时间">
            {{ formatDateTime(detail.resolved_at) }}
          </el-descriptions-item>
          <el-descriptions-item label="最近备注" :span="descColumns === 4 ? 3 : 2">
            {{ detail.remark || '-' }}
          </el-descriptions-item>
        </el-descriptions>
      </el-card>

      <!-- ========== 2. 命中说明 ========== -->
      <el-card shadow="never" class="card">
        <template #header>
          <div class="card-head">命中说明</div>
        </template>

        <el-descriptions :column="2" border>
          <el-descriptions-item label="命中描述" :span="2">
            {{ detail.summary || '-' }}
          </el-descriptions-item>
          <el-descriptions-item label="判断维度">
            {{ detail.rule.category_label }}（{{ detail.rule.category }}）
          </el-descriptions-item>
          <el-descriptions-item label="规则编码">{{ detail.rule.rule_code }}</el-descriptions-item>
          <el-descriptions-item label="判断逻辑" :span="2">
            {{ logicText }}
          </el-descriptions-item>
        </el-descriptions>

        <h4 class="sub-title">阈值配置</h4>
        <el-table v-if="thresholdRows.length" :data="thresholdRows" border size="small">
          <el-table-column prop="label" label="参数" min-width="160" />
          <el-table-column prop="key" label="配置键" width="220" />
          <el-table-column prop="value" label="阈值" min-width="160" />
        </el-table>
        <el-empty
          v-else
          :image-size="60"
          description="该规则无额外阈值配置，按内置口径判定"
        />
      </el-card>

      <!-- ========== 3. 证据字段对比 ========== -->
      <el-card shadow="never" class="card">
        <template #header>
          <div class="card-head">
            证据字段对比
            <span class="count">{{ detail.evidence.length }} 条</span>
          </div>
        </template>

        <el-table
          v-if="detail.evidence.length"
          :data="detail.evidence"
          border
          size="small"
          :row-class-name="evidenceRowClass"
        >
          <el-table-column label="来源单据" width="100">
            <template #default="{ row }">
              <el-tag size="small" type="info" effect="plain">
                {{ sourceLabel(row.source_table) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="单号 / ID" width="140" show-overflow-tooltip>
            <template #default="{ row }">
              {{ row.source_no || (row.source_id ? `#${row.source_id}` : '无') }}
            </template>
          </el-table-column>
          <el-table-column label="字段" width="150" show-overflow-tooltip>
            <template #default="{ row }">
              <span :class="{ 'field-hit': row.is_abnormal }">{{ row.field_name || '-' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="字段值" min-width="120" show-overflow-tooltip>
            <template #default="{ row }">
              <span :class="{ 'field-hit': row.is_abnormal }">{{ formatValue(row.field_value) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="对比说明" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ row.description || '-' }}</template>
          </el-table-column>
          <el-table-column label="判定" width="80">
            <template #default="{ row }">
              <el-tag size="small" :type="row.is_abnormal ? 'danger' : 'info'">
                {{ row.is_abnormal ? '命中' : '正常' }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-else :image-size="60" description="暂无证据字段" />
      </el-card>

      <!-- ========== 4. 关联单据 ========== -->
      <el-card shadow="never" class="card">
        <template #header>
          <div class="card-head">关联单据（按交易号 {{ detail.transaction_id }} 关联）</div>
        </template>

        <el-collapse v-model="activeDocs">
          <el-collapse-item v-for="group in DOC_GROUPS" :key="group.key" :name="group.key">
            <template #title>
              <div class="doc-group-title">
                <el-icon><Document /></el-icon>
                <span>{{ group.label }}</span>
                <el-tag
                  size="small"
                  :type="docsOf(group.key).length ? 'success' : 'info'"
                  effect="plain"
                >
                  {{ docsOf(group.key).length }} 条
                </el-tag>
              </div>
            </template>

            <el-empty
              v-if="!docsOf(group.key).length"
              :image-size="50"
              :description="`无${group.label}记录`"
            />
            <div
              v-for="(doc, idx) in docsOf(group.key)"
              :key="`${group.key}-${doc.id ?? idx}`"
              class="doc-block"
            >
              <div class="doc-block-title">{{ group.label }} #{{ idx + 1 }}</div>
              <el-descriptions :column="docColumns" border size="small">
                <el-descriptions-item
                  v-for="field in group.fields"
                  :key="field.key"
                  :label="field.label"
                >
                  {{ formatValue(doc[field.key]) }}
                </el-descriptions-item>
              </el-descriptions>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-card>

      <!-- ========== 5. 建议核查动作 ========== -->
      <el-card shadow="never" class="card">
        <template #header>
          <div class="card-head">建议核查动作</div>
        </template>
        <el-alert
          type="warning"
          :closable="false"
          show-icon
          :title="detail.suggestion || '暂无建议动作，请按规则维度人工核查。'"
        />
      </el-card>

      <!-- ========== 6. 处置操作 ========== -->
      <el-card shadow="never" class="card">
        <template #header>
          <div class="card-head">处置操作</div>
        </template>

        <el-form label-width="90px" class="dispose-form">
          <el-form-item label="处置状态" required>
            <el-select v-model="form.status" class="w-200" placeholder="请选择处置状态">
              <el-option
                v-for="opt in STATUS_OPTIONS"
                :key="opt.value"
                :label="opt.label"
                :value="opt.value"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="处置人">
            <el-input
              v-model="form.assignee"
              class="w-240"
              maxlength="64"
              placeholder="选填，默认沿用当前处置人"
            />
          </el-form-item>

          <el-form-item label="处置备注">
            <el-input
              v-model="form.remark"
              type="textarea"
              :rows="3"
              maxlength="2000"
              show-word-limit
              placeholder="填写核查过程、结论或整改情况"
            />
          </el-form-item>

          <el-form-item>
            <el-button type="primary" :loading="submitting" @click="submit">提交处置</el-button>
            <el-button :disabled="submitting" @click="syncForm">重置</el-button>
          </el-form-item>
        </el-form>
      </el-card>

      <!-- ========== 7. 处置记录时间线 ========== -->
      <el-card shadow="never" class="card">
        <template #header>
          <div class="card-head">
            处置记录
            <span class="count">{{ detail.disposition_records.length }} 条</span>
          </div>
        </template>

        <el-timeline v-if="detail.disposition_records.length">
          <el-timeline-item
            v-for="rec in detail.disposition_records"
            :key="rec.log_id"
            :timestamp="formatDateTime(rec.created_at)"
            placement="top"
            :type="statusTagOf(rec.to_status)"
          >
            <div class="timeline-head">
              <el-tag size="small" :type="statusTagOf(rec.to_status)">
                {{ rec.to_status_label }}
              </el-tag>
              <span class="from">
                由「{{ rec.from_status_label || '-' }}」变更
              </span>
            </div>
            <div class="timeline-meta">处置人：{{ rec.assignee || rec.actor || '-' }}</div>
            <div v-if="rec.remark" class="timeline-remark">备注：{{ rec.remark }}</div>
          </el-timeline-item>
        </el-timeline>
        <el-empty v-else :image-size="60" description="暂无处置记录" />
      </el-card>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft, Document } from '@element-plus/icons-vue'

import {
  getException,
  updateExceptionStatus,
  type DocumentRecord,
  type ExceptionDetailData,
  type ExceptionEvidenceItem,
  type ExceptionStatus,
  type RiskLevel,
} from '@/api/exceptions'
import { useViewportWidth } from '@/utils/viewport'

type TagType = 'success' | 'warning' | 'info' | 'danger'

// ---------- 枚举 / 文案映射 ----------
const STATUS_OPTIONS: { value: ExceptionStatus; label: string; tag: TagType }[] = [
  { value: 'pending', label: '待核查', tag: 'warning' },
  { value: 'verified', label: '确认异常', tag: 'danger' },
  { value: 'false_positive', label: '误报', tag: 'info' },
  { value: 'closed', label: '已整改', tag: 'success' },
]

const RISK_LABELS: Record<RiskLevel, string> = {
  HIGH: '高风险',
  MEDIUM: '中风险',
  LOW: '低风险',
}

const RISK_TAGS: Record<RiskLevel, TagType> = {
  HIGH: 'danger',
  MEDIUM: 'warning',
  LOW: 'info',
}

const SOURCE_LABELS: Record<string, string> = {
  contract: '合同',
  declaration: '报关单',
  payment: '收付款',
  logistics: '物流单',
  invoice: '发票',
  approval: '审批单',
}

// 常见阈值键的中文说明；未知键原样展示
const THRESHOLD_LABELS: Record<string, string> = {
  gross_margin_pct: '毛利率阈值',
  min_gap_days: '最短收付间隔（天）',
  max_gap_days: '最长收付间隔（天）',
  threshold_pct: '集中度阈值（%）',
  top_n: '统计客户数',
  same_port: '同港口即异常',
  run_payment_loop: '校验资金闭环',
}

// ---------- 关联单据展示配置 ----------
type DocKey = keyof ExceptionDetailData['related_documents']

interface DocGroup {
  key: DocKey
  label: string
  fields: { key: string; label: string }[]
}

const DOC_GROUPS: DocGroup[] = [
  {
    key: 'contracts',
    label: '合同',
    fields: [
      { key: 'contract_no', label: '合同号' },
      { key: 'contract_date', label: '合同日期' },
      { key: 'customer_name', label: '客户' },
      { key: 'supplier_name', label: '供应商' },
      { key: 'amount', label: '金额' },
      { key: 'currency', label: '币种' },
      { key: 'approval_status', label: '审批状态' },
    ],
  },
  {
    key: 'declarations',
    label: '报关',
    fields: [
      { key: 'declaration_no', label: '报关单号' },
      { key: 'contract_no', label: '关联合同' },
      { key: 'customs_date', label: '报关日期' },
      { key: 'customs_currency', label: '币种' },
      { key: 'declaration_amount', label: '报关金额' },
      { key: 'direction', label: '方向' },
    ],
  },
  {
    key: 'logistics',
    label: '物流',
    fields: [
      { key: 'shipment_no', label: '物流单号' },
      { key: 'origin_port', label: '起运港' },
      { key: 'dest_port', label: '目的港' },
      { key: 'ship_date', label: '发运日期' },
      { key: 'arrival_date', label: '到港日期' },
      { key: 'transport_mode', label: '运输方式' },
    ],
  },
  {
    key: 'payments',
    label: '资金',
    fields: [
      { key: 'payment_no', label: '收付单号' },
      { key: 'payment_date', label: '日期' },
      { key: 'direction', label: '方向' },
      { key: 'payer_name', label: '付款方' },
      { key: 'payee_name', label: '收款方' },
      { key: 'amount', label: '金额' },
      { key: 'currency', label: '币种' },
      { key: 'payment_method', label: '支付方式' },
    ],
  },
  {
    key: 'invoices',
    label: '发票',
    fields: [
      { key: 'invoice_no', label: '发票号' },
      { key: 'issue_date', label: '开票日期' },
      { key: 'issuer_name', label: '开票方' },
      { key: 'receiver_name', label: '受票方' },
      { key: 'amount', label: '金额' },
      { key: 'tax_amount', label: '税额' },
      { key: 'total_amount', label: '价税合计' },
    ],
  },
  {
    key: 'approvals',
    label: '审批',
    fields: [
      { key: 'approval_type', label: '审批类型' },
      { key: 'approver', label: '审批人' },
      { key: 'approve_date', label: '审批日期' },
      { key: 'decision', label: '决策' },
      { key: 'remark', label: '备注' },
    ],
  },
]

// ---------- 页面状态 ----------
const route = useRoute()
const router = useRouter()
const viewportWidth = useViewportWidth()

// 窄屏减少描述列数，避免标签竖排换行挤压内容
const descColumns = computed(() => (viewportWidth.value < 1200 ? 2 : 4))
const docColumns = computed(() => (viewportWidth.value < 1100 ? 2 : 3))

const detail = ref<ExceptionDetailData | null>(null)
const loading = ref(false)
const notFound = ref(false)
const submitting = ref(false)

const activeDocs = ref<(string | number)[]>(DOC_GROUPS.map((g) => g.key))

const form = reactive<{ status: ExceptionStatus; assignee: string; remark: string }>({
  status: 'pending',
  assignee: '',
  remark: '',
})

const exceptionId = computed(() => Number(route.params.id))

// ---------- 展示辅助 ----------
const riskLabel = (level: string): string =>
  RISK_LABELS[level as RiskLevel] ?? level

const riskTag = (level: string): TagType =>
  RISK_TAGS[level as RiskLevel] ?? 'info'

function statusTagOf(status: string): TagType {
  return STATUS_OPTIONS.find((o) => o.value === status)?.tag ?? 'info'
}

const statusTag = (status: string): TagType => statusTagOf(status)

const sourceLabel = (table: string): string => SOURCE_LABELS[table] ?? (table || '-')

function formatValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '-'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (typeof value === 'number') {
    return Number.isInteger(value) ? String(value) : value.toFixed(2)
  }
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function formatDateTime(value?: string | null): string {
  if (!value) return '-'
  return String(value).replace('T', ' ').slice(0, 19)
}

const docsOf = (key: DocKey): DocumentRecord[] =>
  detail.value?.related_documents?.[key] ?? []

const thresholdRows = computed(() => {
  const map = detail.value?.rule.threshold_json ?? {}
  return Object.entries(map).map(([key, value]) => ({
    key,
    label: THRESHOLD_LABELS[key] || key,
    value: formatValue(value),
  }))
})

const logicText = computed(() => {
  if (!detail.value) return '-'
  const { rule_name, rule_code, category_label } = detail.value.rule
  if (!thresholdRows.value.length) {
    return `按「${category_label}」维度执行规则「${rule_name}」（${rule_code}），该规则无额外阈值，满足内置判定条件即命中。`
  }
  return `按「${category_label}」维度执行规则「${rule_name}」（${rule_code}），以「阈值配置」中的参数为判定边界，满足条件即命中。`
})

const evidenceRowClass = ({ row }: { row: ExceptionEvidenceItem }): string =>
  row.is_abnormal ? 'abnormal-row' : ''

// ---------- 数据加载 ----------
async function load(): Promise<void> {
  if (!Number.isFinite(exceptionId.value)) {
    notFound.value = true
    return
  }
  loading.value = true
  notFound.value = false
  try {
    detail.value = await getException(exceptionId.value)
    syncForm()
  } catch {
    detail.value = null
    notFound.value = true
  } finally {
    loading.value = false
  }
}

function syncForm(): void {
  if (!detail.value) return
  form.status = detail.value.status
  form.assignee = detail.value.assignee ?? ''
  form.remark = detail.value.remark ?? ''
}

// ---------- 处置提交 ----------
async function submit(): Promise<void> {
  if (!detail.value) return
  if (!form.status) {
    ElMessage.warning('请选择处置状态')
    return
  }

  submitting.value = true
  try {
    const result = await updateExceptionStatus(detail.value.id, {
      status: form.status,
      assignee: form.assignee.trim() || undefined,
      remark: form.remark.trim() || undefined,
    })
    ElMessage.success(result.changed ? `已更新为「${result.status_label}」` : '状态与备注均未变化')
    await load()
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    submitting.value = false
  }
}

function goBack(): void {
  router.push({ name: 'Exceptions' })
}

onMounted(load)

// 同一组件在 /exceptions/1 → /exceptions/2 间复用，参数变化时重新加载
watch(
  () => route.params.id,
  () => load(),
)
</script>

<style scoped>
.detail-page { max-width: 1200px; }
.skeleton { background: #fff; border-radius: 8px; padding: 24px; }

.card { margin-bottom: 16px; }
.card-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
  color: #1f2d3d;
}
.card-head .count { color: #909399; font-size: 12px; font-weight: 400; }

/* 顶部摘要 */
.summary-card { border-left: 4px solid #e6a23c; }
.summary-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 18px;
}
.back { padding: 0; margin-bottom: 8px; }
.title-row { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.title-row h2 { margin: 0; font-size: 20px; color: #1f2d3d; }
.sub { margin-top: 8px; color: #909399; font-size: 12px; }

.object-box {
  min-width: 220px;
  padding: 12px 16px;
  background: #f5f7fa;
  border-radius: 6px;
  text-align: right;
}
.object-label { color: #909399; font-size: 12px; margin-bottom: 4px; }
.object-value { color: #303133; font-size: 16px; font-weight: 700; font-family: monospace; }

.sub-title { margin: 18px 0 10px; font-size: 14px; color: #303133; }

/* 证据高亮 */
:deep(.abnormal-row) td { background: #fef0f0 !important; }
.field-hit { color: #f56c6c; font-weight: 700; }

/* 关联单据 */
.doc-group-title { display: flex; align-items: center; gap: 8px; font-weight: 600; }
.doc-block { margin: 8px 0 16px; }
.doc-block-title { margin-bottom: 8px; color: #606266; font-size: 13px; }

/* 处置表单 */
.dispose-form { max-width: 760px; }
.w-200 { width: 200px; }
.w-240 { width: 240px; }

/* 时间线 */
.timeline-head { display: flex; align-items: center; gap: 8px; }
.timeline-head .from { color: #909399; font-size: 12px; }
.timeline-meta { margin-top: 6px; color: #606266; font-size: 13px; }
.timeline-remark { margin-top: 4px; color: #303133; font-size: 13px; }

@media (max-width: 900px) {
  .summary-head { flex-direction: column; gap: 12px; }
  .object-box { width: 100%; min-width: 0; text-align: left; }
  .dispose-form { max-width: 100%; }
  .w-200, .w-240 { width: 100%; }
}
</style>
