<!--
  src/views/Detection.vue
  检测执行页 /detection
  ------------------------------------------------------------
  1) 选择业务日期区间与规则（默认全部已启用规则）
  2) 一键调用 POST /detect，展示任务ID / 命中总数 / 各规则命中
  3) 展示被跳过的规则及原因，支持跳转到本次检测的异常清单
  复用既有后端接口，无新增接口。
-->
<template>
  <div class="detection-page">
    <!-- 页头 -->
    <el-card shadow="never" class="page-head">
      <div class="head">
        <div>
          <h2>检测执行</h2>
          <p>按业务单据日期区间执行已启用规则，命中结果写入异常清单并留痕审计。</p>
        </div>
        <el-tag type="info" effect="plain">12 条硬规则 · 六类维度</el-tag>
      </div>
    </el-card>

    <!-- 检测配置 -->
    <el-card shadow="never" class="config-card">
      <template #header>
        <div class="card-head">检测配置</div>
      </template>

      <el-form label-width="100px" class="config-form" @submit.prevent>
        <el-form-item label="业务日期">
          <el-date-picker
            v-model="dateRange"
            type="daterange"
            value-format="YYYY-MM-DD"
            range-separator="至"
            start-placeholder="开始日期"
            end-placeholder="结束日期"
            :disabled="running"
            class="date-range"
          />
          <span class="tip">按合同 / 报关 / 收付等业务日期筛选，默认覆盖近两年</span>
        </el-form-item>

        <el-form-item label="执行规则">
          <el-select
            v-model="selectedRuleIds"
            multiple
            collapse-tags
            collapse-tags-tooltip
            filterable
            clearable
            :disabled="running"
            placeholder="留空 = 全部已启用规则"
            class="rule-select"
          >
            <el-option
              v-for="rule in rules"
              :key="rule.id"
              :label="`${rule.rule_code} · ${rule.rule_name}`"
              :value="rule.id"
              :disabled="!rule.enabled"
            />
          </el-select>
          <span class="tip">已停用规则不可选；留空时自动执行全部已启用规则</span>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :icon="Cpu" :loading="running" @click="handleRun">
            {{ running ? '检测中…' : '开始检测' }}
          </el-button>
          <el-button :disabled="running" @click="resetForm">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 检测结果 -->
    <el-card v-if="result" shadow="never" class="result-card">
      <template #header>
        <div class="card-head">
          检测结果
          <el-tag :type="result.total_hits ? 'warning' : 'success'" effect="dark">
            {{ result.total_hits ? `命中 ${result.total_hits} 条` : '未发现异常' }}
          </el-tag>
        </div>
      </template>

      <el-descriptions :column="descColumns" border class="result-desc">
        <el-descriptions-item label="任务ID">#{{ result.batch_id }}</el-descriptions-item>
        <el-descriptions-item label="任务状态">
          <el-tag size="small" type="success">{{ result.status }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="检测区间">
          {{ result.date_from }} 至 {{ result.date_to }}
        </el-descriptions-item>
        <el-descriptions-item label="覆盖业务对象">{{ result.transaction_count }}</el-descriptions-item>
        <el-descriptions-item label="命中总数">{{ result.total_hits }}</el-descriptions-item>
        <el-descriptions-item label="耗时">{{ result.duration_ms }} ms</el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ formatDateTime(result.started_at) }}</el-descriptions-item>
        <el-descriptions-item label="结束时间">{{ formatDateTime(result.finished_at) }}</el-descriptions-item>
      </el-descriptions>

      <div class="result-actions">
        <el-button type="primary" @click="goExceptions">查看本次异常清单</el-button>
        <el-button :disabled="running" @click="handleRun">再次检测</el-button>
      </div>

      <el-alert
        v-if="result.total_hits === 0"
        type="success"
        :closable="false"
        show-icon
        title="本次检测未命中任何异常，可放宽业务日期区间或检查数据是否已导入。"
        class="result-alert"
      />

      <h4 class="sub-title">各规则命中数</h4>
      <el-table :data="result.rule_hit_counts" border size="small" max-height="320">
        <el-table-column prop="rule_id" label="规则ID" width="80" />
        <el-table-column prop="rule_code" label="规则编号" width="170" show-overflow-tooltip />
        <el-table-column prop="rule_name" label="规则名称" min-width="220" show-overflow-tooltip />
        <el-table-column label="命中数" width="100" align="right">
          <template #default="{ row }">
            <span :class="{ 'hit-count': row.hit_count > 0 }">{{ row.hit_count }}</span>
          </template>
        </el-table-column>
      </el-table>

      <template v-if="result.skipped_rules.length">
        <h4 class="sub-title">跳过规则（{{ result.skipped_rules.length }} 条）</h4>
        <el-alert type="info" :closable="false" show-icon>
          <div v-for="item in result.skipped_rules" :key="item.rule_id" class="skip-item">
            规则 #{{ item.rule_id }}：{{ item.reason }}
          </div>
        </el-alert>
      </template>
    </el-card>

    <!-- 未执行时的说明 -->
    <el-card v-else shadow="never" class="empty-card">
      <el-empty :image-size="70" description="尚未执行检测">
        <p class="empty-tip">先导入业务数据，再点击「开始检测」；命中结果可在异常清单中筛选任务ID查看。</p>
      </el-empty>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Cpu } from '@element-plus/icons-vue'

import { runDetection, type DetectResultData } from '@/api/detect'
import { listRules, type RuleItem } from '@/api/rules'
import { useViewportWidth } from '@/utils/viewport'

const router = useRouter()
const viewportWidth = useViewportWidth()
const descColumns = computed(() => (viewportWidth.value < 1100 ? 2 : 4))

// ---------- 表单 ----------
const rules = ref<RuleItem[]>([])
const dateRange = ref<string[] | null>(defaultDateRange())
const selectedRuleIds = ref<number[]>([])

const running = ref(false)
const result = ref<DetectResultData | null>(null)

// ---------- 日期辅助（本地时区） ----------
function ymd(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function defaultDateRange(): string[] {
  const end = new Date()
  const start = new Date()
  start.setFullYear(start.getFullYear() - 2)
  return [ymd(start), ymd(end)]
}

function formatDateTime(value?: string | null): string {
  if (!value) return '-'
  return String(value).replace('T', ' ').slice(0, 19)
}

function resetForm(): void {
  dateRange.value = defaultDateRange()
  selectedRuleIds.value = []
  result.value = null
}

// ---------- 加载规则 ----------
async function loadRules(): Promise<void> {
  try {
    rules.value = await listRules()
  } catch {
    // 错误提示由 request 拦截器统一处理
  }
}

// ---------- 执行检测 ----------
async function handleRun(): Promise<void> {
  const [dateFrom, dateTo] = dateRange.value ?? []
  if (!dateFrom || !dateTo) {
    ElMessage.warning('请选择业务日期区间')
    return
  }
  if (dateFrom > dateTo) {
    ElMessage.warning('开始日期不能晚于结束日期')
    return
  }

  running.value = true
  try {
    const data = await runDetection({
      date_from: dateFrom,
      date_to: dateTo,
      rule_ids: selectedRuleIds.value.length ? selectedRuleIds.value : undefined,
    })
    result.value = data
    if (data.total_hits > 0) ElMessage.warning(`检测完成：命中 ${data.total_hits} 条异常`)
    else ElMessage.success('检测完成：未发现异常')
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    running.value = false
  }
}

function goExceptions(): void {
  if (!result.value) return
  router.push({ name: 'Exceptions', query: { batch_id: String(result.value.batch_id) } })
}

onMounted(loadRules)
</script>

<style scoped>
.detection-page { max-width: 1200px; }

.page-head { margin-bottom: 16px; }
.head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.head h2 { margin: 0 0 6px; font-size: 20px; color: #1f2d3d; }
.head p { margin: 0; color: #5a6b7f; font-size: 13px; }

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-weight: 600;
  color: #1f2d3d;
}

.config-card { margin-bottom: 16px; }
.config-form :deep(.el-form-item) { margin-bottom: 16px; }
.date-range { max-width: 360px; }
.rule-select { width: 420px; max-width: 100%; }
.tip { margin-left: 12px; color: #909399; font-size: 12px; }

.result-card { margin-bottom: 16px; }
.result-desc { margin-bottom: 16px; }
.result-actions { display: flex; gap: 8px; margin-bottom: 12px; }
.result-alert { margin-bottom: 12px; }
.sub-title { margin: 18px 0 10px; font-size: 14px; color: #303133; }
.hit-count { color: #f56c6c; font-weight: 700; }
.skip-item { line-height: 1.7; font-size: 13px; }

.empty-card { margin-bottom: 16px; }
.empty-tip { margin: 0; color: #909399; font-size: 13px; }

@media (max-width: 900px) {
  .head { flex-direction: column; align-items: flex-start; }
  .tip { display: block; margin: 6px 0 0; }
  .rule-select { width: 100%; }
  .date-range { width: 100%; }
}
</style>
