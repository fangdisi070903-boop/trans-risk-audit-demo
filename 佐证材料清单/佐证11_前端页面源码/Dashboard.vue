<!--
  src/views/Dashboard.vue
  首页 /dashboard
  ------------------------------------------------------------
  指标卡：异常总数 / 待核查 / 确认异常 / 高风险
  图表：风险等级分布饼图、六类维度命中柱状图、近 7 天趋势折线图
  最近异常：取最新 5 条，点击进入详情
  数据来源：GET /api/v1/exceptions（现有接口聚合，无新增后端接口）
-->
<template>
  <div v-loading="loading" class="dashboard-page">
    <!-- 页头 -->
    <div class="page-head">
      <div>
        <h1>风险总览</h1>
        <p>异常分布、六类维度命中与近 7 天趋势</p>
      </div>
      <div class="head-actions">
        <el-button :icon="Refresh" :loading="loading" @click="loadDashboard">刷新</el-button>
        <el-button type="primary" @click="goList">异常清单</el-button>
      </div>
    </div>

    <!-- 指标卡 -->
    <el-row :gutter="16" class="metric-row">
      <el-col v-for="card in metricCards" :key="card.label" :xs="24" :sm="12" :lg="6">
        <el-card shadow="hover" class="metric-card" :class="card.cls">
          <div class="metric-inner">
            <div class="metric-icon">
              <el-icon :size="26"><component :is="card.icon" /></el-icon>
            </div>
            <div class="metric-text">
              <div class="metric-label">{{ card.label }}</div>
              <div class="metric-value">{{ card.value }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 饼图 + 柱状图 -->
    <el-row :gutter="16" class="chart-row">
      <el-col :xs="24" :lg="8">
        <el-card shadow="never" class="chart-card">
          <template #header>
            <div class="card-head">
              <span>风险等级分布</span>
              <span class="count">共 {{ total }} 条</span>
            </div>
          </template>
          <BaseChart v-if="total > 0" :option="pieOption" height="300px" />
          <el-empty v-else :image-size="70" description="暂无异常数据" />
        </el-card>
      </el-col>

      <el-col :xs="24" :lg="16">
        <el-card shadow="never" class="chart-card">
          <template #header>
            <div class="card-head">
              <span>六类维度命中分布</span>
              <span class="count">基于最近 {{ latestCount }} 条</span>
            </div>
          </template>
          <BaseChart :option="barOption" height="300px" />
        </el-card>
      </el-col>
    </el-row>

    <!-- 趋势 -->
    <el-card shadow="never" class="chart-card">
      <template #header>
        <div class="card-head">
          <span>近 7 天异常趋势</span>
          <span class="count">按命中时间（created_at）统计</span>
        </div>
      </template>
      <BaseChart :option="lineOption" height="300px" />
      <p class="chart-note">
        说明：指标卡与风险分布为全量精确统计；维度分布与趋势基于最近 100 条命中聚合，用于 Demo 展示。
      </p>
    </el-card>

    <!-- 最近异常 -->
    <el-card shadow="never" class="recent-card">
      <template #header>
        <div class="card-head">
          <span>最近异常</span>
          <el-button link type="primary" @click="goList">查看全部</el-button>
        </div>
      </template>

      <el-table
        v-if="recent.length"
        :data="recent"
        size="small"
        border
        class="recent-table"
        @row-click="goDetail"
      >
        <el-table-column prop="rule_name" label="规则名称" min-width="170" show-overflow-tooltip />
        <el-table-column prop="transaction_id" label="业务对象" width="140" show-overflow-tooltip />
        <el-table-column label="风险等级" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="dark" :type="riskTagOf(row.risk_level)">
              {{ riskLabelOf(row.risk_level) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="summary" label="命中描述" min-width="300" show-overflow-tooltip />
        <el-table-column label="处置状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" effect="plain" :type="statusTagOf(row.status)">
              {{ row.status_label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="命中时间" width="170">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click.stop="goDetail(row)">详情</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty :image-size="60" description="暂无异常记录" />
        </template>
      </el-table>
      <el-empty v-else :image-size="70" description="暂无异常记录，请先导入数据并执行检测" />
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, markRaw, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import type { EChartsOption } from 'echarts'
import {
  CircleCheckFilled,
  Clock,
  Refresh,
  WarningFilled,
  Warning,
} from '@element-plus/icons-vue'

import BaseChart from '@/components/BaseChart.vue'
import {
  listExceptions,
  type ExceptionListItem,
  type ExceptionListParams,
} from '@/api/exceptions'
import {
  CATEGORY_META,
  riskLabelOf,
  riskTagOf,
  statusTagOf,
} from '@/constants/enums'

const router = useRouter()

// ---------- 状态 ----------
const loading = ref(false)
const recent = ref<ExceptionListItem[]>([])
const latestCount = ref(0)

const counts = reactive({
  pending: 0,
  verified: 0,
  high: 0,
  medium: 0,
  low: 0,
})

const categoryCounts = reactive<Record<string, number>>(
  Object.fromEntries(CATEGORY_META.map((c) => [c.key, 0])),
)

const trendDays = ref<string[]>([])
const trendCounts = ref<number[]>([])

const total = computed(() => counts.high + counts.medium + counts.low)

// ---------- 指标卡 ----------
const metricCards = computed(() => [
  { label: '异常总数', value: total.value, icon: markRaw(WarningFilled), cls: 'is-blue' },
  { label: '待核查', value: counts.pending, icon: markRaw(Clock), cls: 'is-orange' },
  { label: '确认异常', value: counts.verified, icon: markRaw(CircleCheckFilled), cls: 'is-red' },
  { label: '高风险', value: counts.high, icon: markRaw(Warning), cls: 'is-red' },
])

// ---------- 日期辅助（本地时区） ----------
function ymd(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function buildLast7Days(): string[] {
  return Array.from({ length: 7 }, (_, i) => {
    const d = new Date()
    d.setDate(d.getDate() - (6 - i))
    return ymd(d)
  })
}

function formatDateTime(value?: string | null): string {
  if (!value) return '-'
  return String(value).replace('T', ' ').slice(0, 19)
}

// ---------- 数据加载 ----------
async function countBy(params: ExceptionListParams): Promise<number> {
  const data = await listExceptions({ ...params, page: 1, page_size: 1 })
  return data.total ?? 0
}

async function loadDashboard(): Promise<void> {
  loading.value = true
  try {
    const days = buildLast7Days()
    trendDays.value = days

    const [pending, verified, high, medium, low, latest, trend] = await Promise.all([
      countBy({ status: 'pending' }),
      countBy({ status: 'verified' }),
      countBy({ risk_level: 'HIGH' }),
      countBy({ risk_level: 'MEDIUM' }),
      countBy({ risk_level: 'LOW' }),
      listExceptions({ page: 1, page_size: 100 }),
      listExceptions({
        page: 1,
        page_size: 100,
        date_from: days[0],
        date_to: days[6],
      }),
    ])

    counts.pending = pending
    counts.verified = verified
    counts.high = high
    counts.medium = medium
    counts.low = low

    // 最近异常
    recent.value = (latest.items ?? []).slice(0, 5)
    latestCount.value = (latest.items ?? []).length

    // 六类维度分布
    for (const meta of CATEGORY_META) categoryCounts[meta.key] = 0
    for (const item of latest.items ?? []) {
      const key = item.category
      categoryCounts[key] = (categoryCounts[key] ?? 0) + 1
    }

    // 近 7 天趋势
    const dayMap = new Map<string, number>()
    for (const item of trend.items ?? []) {
      const day = String(item.created_at ?? '').slice(0, 10)
      if (!day) continue
      dayMap.set(day, (dayMap.get(day) ?? 0) + 1)
    }
    trendCounts.value = days.map((d) => dayMap.get(d) ?? 0)
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    loading.value = false
  }
}

// ---------- 图表配置 ----------
const pieOption = computed<EChartsOption>(() => ({
  tooltip: {
    trigger: 'item',
    formatter: '{b}：{c} 条（{d}%）',
  },
  legend: {
    bottom: 0,
    icon: 'circle',
    itemWidth: 10,
    itemHeight: 10,
  },
  series: [
    {
      name: '风险等级',
      type: 'pie',
      radius: ['42%', '68%'],
      center: ['50%', '44%'],
      avoidLabelOverlap: true,
      itemStyle: { borderRadius: 6, borderColor: '#fff', borderWidth: 2 },
      label: { formatter: '{b}\n{c}' },
      data: [
        { value: counts.high, name: '高风险', itemStyle: { color: '#f56c6c' } },
        { value: counts.medium, name: '中风险', itemStyle: { color: '#e6a23c' } },
        { value: counts.low, name: '低风险', itemStyle: { color: '#909399' } },
      ],
    },
  ],
}))

const barOption = computed<EChartsOption>(() => ({
  tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
  grid: { left: 48, right: 24, top: 34, bottom: 44 },
  xAxis: {
    type: 'category',
    data: CATEGORY_META.map((c) => c.label),
    axisLabel: { interval: 0, fontSize: 12 },
  },
  yAxis: { type: 'value', minInterval: 1 },
  series: [
    {
      name: '命中数',
      type: 'bar',
      barMaxWidth: 42,
      data: CATEGORY_META.map((c) => categoryCounts[c.key] ?? 0),
      itemStyle: { color: '#409eff', borderRadius: [4, 4, 0, 0] },
      label: { show: true, position: 'top' },
    },
  ],
}))

const lineOption = computed<EChartsOption>(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: 48, right: 24, top: 34, bottom: 44 },
  xAxis: {
    type: 'category',
    boundaryGap: false,
    data: trendDays.value.map((d) => d.slice(5)),
  },
  yAxis: { type: 'value', minInterval: 1 },
  series: [
    {
      name: '异常数',
      type: 'line',
      smooth: true,
      symbolSize: 7,
      data: trendCounts.value,
      itemStyle: { color: '#67c23a' },
      lineStyle: { width: 2 },
      areaStyle: { opacity: 0.12 },
    },
  ],
}))

// ---------- 跳转 ----------
function goList(): void {
  router.push({ name: 'Exceptions' })
}

function goDetail(row: ExceptionListItem): void {
  router.push({ name: 'ExceptionDetail', params: { id: row.id } })
}

onMounted(loadDashboard)
</script>

<style scoped>
.dashboard-page { max-width: 1400px; }

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 18px;
}
.page-head h1 { margin: 0 0 6px; font-size: 22px; color: #1f2d3d; }
.page-head p { margin: 0; color: #8492a6; font-size: 13px; }
.head-actions { display: flex; gap: 8px; }

.metric-row { margin-bottom: 4px; }
.metric-card {
  margin-bottom: 16px;
  border-left: 4px solid #409eff;
  border-radius: 6px;
}
.metric-card.is-orange { border-left-color: #e6a23c; }
.metric-card.is-red { border-left-color: #f56c6c; }

.metric-inner { display: flex; align-items: center; gap: 16px; }
.metric-icon {
  width: 48px;
  height: 48px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #ecf5ff;
  color: #409eff;
}
.is-orange .metric-icon { background: #fdf6ec; color: #e6a23c; }
.is-red .metric-icon { background: #fef0f0; color: #f56c6c; }

.metric-label { color: #8492a6; font-size: 13px; margin-bottom: 6px; }
.metric-value { font-size: 26px; font-weight: 700; color: #1f2d3d; line-height: 1; }

.chart-row { margin-bottom: 0; }
.chart-card { margin-bottom: 16px; }
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
  color: #1f2d3d;
}
.card-head .count { color: #909399; font-size: 12px; font-weight: 400; }

.chart-note { margin: 6px 0 0; color: #a0a6ad; font-size: 12px; }

.recent-card { margin-bottom: 16px; }
.recent-table :deep(.el-table__row) { cursor: pointer; }
</style>
