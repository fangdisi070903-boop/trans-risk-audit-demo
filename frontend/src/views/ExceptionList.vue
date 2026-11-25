<!--
  src/views/ExceptionList.vue
  异常列表页 /exceptions
  ------------------------------------------------------------
  筛选：任务ID / 规则 / 风险等级 / 处置状态 / 命中时间范围
  表格：异常ID / 规则编号 / 规则名称 / 业务对象 / 风险等级 / 命中描述 / 处置状态 / 操作
  能力：分页、列排序、导出 Excel、行点击进入详情、快捷处置
-->
<template>
  <div class="exception-page">
    <!-- 筛选区 -->
    <el-card shadow="never" class="filter-card">
      <el-form :inline="true" class="filter-form" @submit.prevent>
        <el-form-item label="任务">
          <el-input-number
            v-model="filters.batchId"
            :min="1"
            :step="1"
            :controls="false"
            placeholder="任务ID"
            class="w-140"
          />
        </el-form-item>

        <el-form-item label="规则">
          <el-select
            v-model="filters.ruleId"
            placeholder="全部规则"
            clearable
            filterable
            class="w-260"
          >
            <el-option
              v-for="rule in rules"
              :key="rule.id"
              :label="`${rule.rule_code} · ${rule.rule_name}`"
              :value="rule.id"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="风险等级">
          <el-select v-model="filters.riskLevel" placeholder="全部" clearable class="w-130">
            <el-option label="高风险" value="HIGH" />
            <el-option label="中风险" value="MEDIUM" />
            <el-option label="低风险" value="LOW" />
          </el-select>
        </el-form-item>

        <el-form-item label="处置状态">
          <el-select v-model="filters.status" placeholder="全部" clearable class="w-150">
            <el-option
              v-for="opt in STATUS_OPTIONS"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="命中时间">
          <el-date-picker
            v-model="filters.dateRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            class="w-260"
          />
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :icon="Search" :loading="loading" @click="search">查询</el-button>
          <el-button :icon="Refresh" @click="reset">重置</el-button>
          <el-button
            type="success"
            :icon="Download"
            :loading="exporting"
            @click="handleExportWord"
          >
            导出审计报告
          </el-button>
          <el-button
            type="warning"
            :icon="Download"
            :loading="exporting"
            @click="handleExportExcel"
          >
            导出异常明细
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 列表 -->
    <el-card shadow="never" class="table-card">
      <template #header>
        <div class="table-head">
          <span>异常清单</span>
          <span class="total">共 {{ total }} 条</span>
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="rows"
        border
        stripe
        row-key="id"
        class="exception-table"
        :default-sort="showId ? { prop: 'id', order: 'descending' } : undefined"
        @row-click="goDetail"
      >
        <el-table-column v-if="showId" prop="id" label="异常ID" width="84" sortable />
        <el-table-column prop="rule_code" label="规则编号" :width="isNarrow ? 150 : 160" show-overflow-tooltip />
        <el-table-column prop="rule_name" label="规则名称" :min-width="isNarrow ? 130 : 160" show-overflow-tooltip />
        <el-table-column prop="transaction_id" label="业务对象" :width="isNarrow ? 120 : 140" show-overflow-tooltip />

        <el-table-column
          prop="risk_level"
          label="风险等级"
          :width="isNarrow ? 96 : 104"
          sortable
          :sort-method="sortByRisk"
        >
          <template #default="{ row }">
            <el-tag :type="riskTag(row.risk_level)" effect="dark" size="small">
              {{ riskLabel(row.risk_level) }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column
          v-if="showSummary"
          prop="summary"
          label="命中描述"
          min-width="180"
          show-overflow-tooltip
        />

        <el-table-column
          prop="status"
          label="处置状态"
          width="110"
          sortable
          :sort-method="sortByStatus"
        >
          <template #default="{ row }">
            <el-tag :type="statusTag(row.status)" size="small" effect="plain">
              {{ row.status_label }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column label="操作" :width="isNarrow ? 150 : 180" :fixed="isNarrow ? false : 'right'">
          <template #default="{ row }">
            <div class="ops" @click.stop>
              <el-button link type="primary" @click="goDetail(row)">详情</el-button>
              <el-dropdown
                trigger="click"
                @command="(cmd: string) => handleCommand(row, cmd)"
              >
                <el-button link type="warning">
                  处置<el-icon class="el-icon--right"><ArrowDown /></el-icon>
                </el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item
                      v-for="opt in STATUS_OPTIONS"
                      :key="opt.value"
                      :command="opt.value"
                      :disabled="row.status === opt.value"
                    >
                      {{ opt.label }}
                    </el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
              <el-button link type="danger" @click="handleDelete(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>

        <template #empty>
          <el-empty description="暂无异常记录" />
        </template>
      </el-table>

      <div class="pager">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          background
          :page-sizes="[10, 20, 50, 100]"
          :total="total"
          layout="total, sizes, prev, pager, next, jumper"
          @size-change="handleSizeChange"
          @current-change="handleCurrentChange"
        />
      </div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Download, Refresh, Search } from '@element-plus/icons-vue'

import {
  deleteException,
  exportAuditReportWord,
  exportExceptions,
  listExceptions,
  updateExceptionStatus,
  type ExceptionListItem,
  type ExceptionListParams,
  type ExceptionStatus,
  type RiskLevel,
} from '@/api/exceptions'
import { listRules, type RuleItem } from '@/api/rules'
import { saveBlob } from '@/utils/download'
import { useViewportWidth } from '@/utils/viewport'

type TagType = 'success' | 'warning' | 'info' | 'danger'

// ---------- 常量映射 ----------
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

const RISK_ORDER: Record<RiskLevel, number> = { HIGH: 3, MEDIUM: 2, LOW: 1 }
const STATUS_ORDER: Record<ExceptionStatus, number> = {
  pending: 1,
  verified: 2,
  false_positive: 3,
  closed: 4,
}

// ---------- 状态 ----------
const router = useRouter()
const route = useRoute()
const viewportWidth = useViewportWidth()

// 窄屏裁剪低优先级列，避免关键字段被挤出可视区
const isNarrow = computed(() => viewportWidth.value < 1100)
const showSummary = computed(() => viewportWidth.value >= 1300)
const showId = computed(() => viewportWidth.value >= 1400)

const rules = ref<RuleItem[]>([])
const rows = ref<ExceptionListItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)
const exporting = ref(false)

const filters = reactive<{
  batchId: number | undefined
  ruleId: number | undefined
  riskLevel: RiskLevel | undefined
  status: ExceptionStatus | undefined
  dateRange: string[] | null
}>({
  batchId: undefined,
  ruleId: undefined,
  riskLevel: undefined,
  status: undefined,
  dateRange: null,
})

// ---------- 展示辅助 ----------
const riskLabel = (level: RiskLevel): string => RISK_LABELS[level] ?? level
const riskTag = (level: RiskLevel): TagType => RISK_TAGS[level] ?? 'info'
const statusTag = (status: ExceptionStatus): TagType =>
  STATUS_OPTIONS.find((o) => o.value === status)?.tag ?? 'info'

const sortByRisk = (a: ExceptionListItem, b: ExceptionListItem): number =>
  RISK_ORDER[a.risk_level] - RISK_ORDER[b.risk_level]

const sortByStatus = (a: ExceptionListItem, b: ExceptionListItem): number =>
  STATUS_ORDER[a.status] - STATUS_ORDER[b.status]

// ---------- 查询参数 ----------
function buildParams(): ExceptionListParams {
  const [from, to] = filters.dateRange ?? []
  // el-select 清空时可能给空字符串，这里统一归一为 undefined，避免后端 int 解析 422
  return {
    batch_id: typeof filters.batchId === 'number' ? filters.batchId : undefined,
    rule_id: typeof filters.ruleId === 'number' ? filters.ruleId : undefined,
    risk_level: filters.riskLevel || undefined,
    status: filters.status || undefined,
    date_from: from || undefined,
    date_to: to || undefined,
  }
}

// ---------- 加载 ----------
async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listExceptions({
      ...buildParams(),
      page: page.value,
      page_size: pageSize.value,
    })
    rows.value = data.items ?? []
    total.value = data.total ?? 0
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    loading.value = false
  }
}

async function loadRules(): Promise<void> {
  try {
    rules.value = await listRules()
  } catch {
    // 规则下拉加载失败不阻塞列表
  }
}

function search(): void {
  page.value = 1
  load()
}

function reset(): void {
  filters.batchId = undefined
  filters.ruleId = undefined
  filters.riskLevel = undefined
  filters.status = undefined
  filters.dateRange = null
  page.value = 1
  load()
}

function handleSizeChange(size: number): void {
  pageSize.value = size
  page.value = 1
  load()
}

function handleCurrentChange(current: number): void {
  page.value = current
  load()
}

// ---------- 行操作 ----------
function goDetail(row: ExceptionListItem): void {
  router.push({ name: 'ExceptionDetail', params: { id: row.id } })
}

async function quickUpdate(row: ExceptionListItem, status: ExceptionStatus): Promise<void> {
  if (row.status === status) return
  try {
    const result = await updateExceptionStatus(row.id, { status })
    ElMessage.success(result.changed ? `已更新为「${result.status_label}」` : '状态未变化')
    await load()
  } catch {
    // 错误提示由 request 拦截器统一处理
  }
}

function handleCommand(row: ExceptionListItem, command: string | number | object): void {
  quickUpdate(row, command as ExceptionStatus)
}

async function handleDelete(row: ExceptionListItem): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确认删除异常 #${row.id}（${row.transaction_id} · ${row.rule_name}）？删除后不可恢复。`,
      '删除异常',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }

  try {
    const result = await deleteException(row.id)
    ElMessage.success(`已删除异常 #${result.id}，同步清理证据 ${result.deleted_evidence} 条`)
    // 删除当前页最后一条时回退到上一页
    if (rows.value.length === 1 && page.value > 1) {
      page.value -= 1
    }
    await load()
  } catch {
    // 错误提示由 request 拦截器统一处理
  }
}

// ---------- 导出 ----------
async function handleExportWord(): Promise<void> {
  exporting.value = true
  try {
    const { blob, filename } = await exportAuditReportWord()
    saveBlob(blob, filename)
    ElMessage.success(`已导出：${filename}`)
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    exporting.value = false
  }
}

async function handleExportExcel(): Promise<void> {
  exporting.value = true
  try {
    const { blob, filename } = await exportExceptions(buildParams())
    saveBlob(blob, filename)
    ElMessage.success(`已导出：${filename}`)
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    exporting.value = false
  }
}

// ---------- 初始化 ----------
onMounted(() => {
  // 从检测执行页跳转时按任务 ID 过滤
  const queryBatchId = Number(route.query.batch_id)
  if (Number.isFinite(queryBatchId) && queryBatchId > 0) {
    filters.batchId = queryBatchId
  }
  loadRules()
  load()
})
</script>

<style scoped>
.exception-page { max-width: 1500px; }

.filter-card { margin-bottom: 16px; }
.filter-form :deep(.el-form-item) { margin-bottom: 10px; }

.w-130 { width: 130px; }
.w-140 { width: 140px; }
.w-150 { width: 150px; }
.w-260 { width: 260px; }

.table-card { margin-bottom: 16px; }
.table-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}
.table-head .total { color: #909399; font-size: 13px; font-weight: 400; }

.exception-table :deep(.el-table__row) { cursor: pointer; }
.ops { display: flex; align-items: center; gap: 4px; }

.pager { display: flex; justify-content: flex-end; margin-top: 16px; }
</style>
