<!--
  src/views/TransactionList.vue
  交易查询页 /transactions
  ------------------------------------------------------------
  底稿台账：以合同为主表展示全部原始交易
  穿透核查：
    - 关联异常数 Tag 可点击 → 抽屉展示该交易关联异常
    - 操作列【详情】→ 抽屉展示合同 + 报关 / 物流 / 资金 / 发票 / 审批全貌
-->
<template>
  <div class="transaction-page">
    <!-- 搜索区 -->
    <el-card shadow="never" class="filter-card">
      <el-form :inline="true" class="filter-form" @submit.prevent>
        <el-form-item label="合同号">
          <el-input
            v-model="keyword"
            placeholder="输入合同号 / 交易单号，支持模糊查询"
            clearable
            class="w-320"
            :prefix-icon="Search"
            @keyup.enter="search"
            @clear="search"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :icon="Search" :loading="loading" @click="search">
            查询
          </el-button>
          <el-button :icon="Refresh" @click="reset">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 台账列表 -->
    <el-card shadow="never" class="table-card">
      <template #header>
        <div class="table-head">
          <span>交易台账</span>
          <span class="total">共 {{ total }} 笔</span>
        </div>
      </template>

      <el-table v-loading="loading" :data="rows" border stripe row-key="id" class="trade-table">
        <el-table-column prop="contract_no" label="合同号" min-width="170" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="contract-cell">
              <span>{{ row.contract_no }}</span>
              <span v-if="row.transaction_id" class="txn">{{ row.transaction_id }}</span>
            </div>
          </template>
        </el-table-column>

        <el-table-column prop="customer_name" label="客户名称" min-width="220" show-overflow-tooltip />

        <el-table-column prop="amount" label="合同金额" width="150" align="right">
          <template #default="{ row }">
            <span class="amount">{{ formatAmount(row.amount) }}</span>
          </template>
        </el-table-column>

        <el-table-column prop="currency" label="币种" width="90" align="center" />

        <el-table-column prop="contract_date" label="签订日期" width="130" align="center">
          <template #default="{ row }">{{ row.contract_date || '-' }}</template>
        </el-table-column>

        <el-table-column label="关联异常数" width="130" align="center">
          <template #default="{ row }">
            <el-tag
              v-if="row.anomaly_count > 0"
              type="danger"
              effect="dark"
              size="small"
              class="anomaly-tag"
              title="点击穿透查看异常清单"
              @click.stop="openExceptions(row)"
            >
              {{ row.anomaly_count }} 条
            </el-tag>
            <span v-else class="no-anomaly">0</span>
          </template>
        </el-table-column>

        <el-table-column label="操作" width="150" align="center">
          <template #default="{ row }">
            <div class="ops" @click.stop>
              <el-button link type="primary" :icon="View" @click="openDetails(row)">详情</el-button>
              <el-button link type="danger" :icon="Delete" @click="handleDelete(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>

        <template #empty>
          <el-empty description="暂无交易数据，请先在数据导入页上传合同等单据" />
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

    <!-- ========== 抽屉 1：关联异常清单 ========== -->
    <el-drawer
      v-model="excVisible"
      size="min(620px, 94vw)"
      :title="`关联异常 · ${excTarget?.contract_no || ''}`"
      class="exc-drawer"
    >
      <div v-loading="excLoading" class="drawer-body">
        <div v-if="excItems.length" class="drawer-summary">
          <el-tag type="danger" effect="dark" size="small">{{ excItems.length }} 条命中</el-tag>
          <span class="sub">
            交易号 {{ excTarget?.transaction_id || '-' }} ·
            涉及 {{ riskSummary }}
          </span>
        </div>

        <el-table v-if="excItems.length" :data="excItems" border size="small" class="doc-table">
          <el-table-column label="规则" min-width="190">
            <template #default="{ row }">
              <div class="rule-cell">
                <span class="rule-name">{{ row.rule_name }}</span>
                <span class="rule-code">{{ row.rule_code }}</span>
              </div>
            </template>
          </el-table-column>

          <el-table-column label="风险等级" width="94" align="center">
            <template #default="{ row }">
              <el-tag size="small" effect="dark" :type="riskTagOf(row.risk_level)">
                {{ riskLabelOf(row.risk_level) }}
              </el-tag>
            </template>
          </el-table-column>

          <el-table-column label="处置状态" width="96" align="center">
            <template #default="{ row }">
              <el-tag size="small" effect="plain" :type="statusTagOf(row.status)">
                {{ statusLabel(row.status) }}
              </el-tag>
            </template>
          </el-table-column>

          <el-table-column label="命中描述" min-width="240" show-overflow-tooltip>
            <template #default="{ row }">{{ row.summary || '-' }}</template>
          </el-table-column>

          <el-table-column label="命中时间" width="140" align="center">
            <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
          </el-table-column>

          <el-table-column label="操作" width="76" align="center">
            <template #default="{ row }">
              <el-button link type="primary" @click="goException(row.id)">查看</el-button>
            </template>
          </el-table-column>

          <template #empty>
            <el-empty :image-size="60" description="该交易暂无关联异常" />
          </template>
        </el-table>

        <el-empty v-else-if="!excLoading" :image-size="80" description="该交易暂无关联异常" />
      </div>
    </el-drawer>

    <!-- ========== 抽屉 2：交易全貌 ========== -->
    <el-drawer
      v-model="detailVisible"
      size="min(980px, 96vw)"
      :title="`交易全貌 · ${detailTarget?.contract_no || ''}`"
      class="detail-drawer"
    >
      <div v-loading="detailLoading" class="drawer-body">
        <template v-if="detail">
          <!-- 基础信息 -->
          <div class="section-title">基础信息</div>
          <el-descriptions :column="2" border class="contract-desc">
            <el-descriptions-item label="合同号">{{ detail.contract.contract_no }}</el-descriptions-item>
            <el-descriptions-item label="交易单号">{{ detail.contract.transaction_id || '-' }}</el-descriptions-item>
            <el-descriptions-item label="客户名称">{{ detail.contract.customer_name }}</el-descriptions-item>
            <el-descriptions-item label="客户国别">{{ detail.contract.customer_country || '-' }}</el-descriptions-item>
            <el-descriptions-item label="供应商">{{ detail.contract.supplier_name }}</el-descriptions-item>
            <el-descriptions-item label="供应商国别">{{ detail.contract.supplier_country || '-' }}</el-descriptions-item>
            <el-descriptions-item label="合同金额">
              <span class="num">{{ formatAmount(detail.contract.amount) }} {{ detail.contract.currency }}</span>
            </el-descriptions-item>
            <el-descriptions-item label="签订日期">{{ detail.contract.contract_date || '-' }}</el-descriptions-item>
            <el-descriptions-item label="审批状态">
              <el-tag size="small" :type="contractApprovalTag(detail.contract.approval_status)" effect="plain">
                {{ contractApprovalLabel(detail.contract.approval_status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="台账创建时间">
              {{ formatDateTime(detail.contract.created_at) }}
            </el-descriptions-item>
            <el-descriptions-item label="货描" :span="2">
              {{ detail.contract.product_desc || '-' }}
            </el-descriptions-item>
          </el-descriptions>

          <!-- 单据数量概览 -->
          <div class="doc-stats">
            <div class="stat">
              <span class="num">{{ detail.declarations.length }}</span><span class="label">报关单</span>
            </div>
            <div class="stat">
              <span class="num">{{ detail.logistics.length }}</span><span class="label">物流单</span>
            </div>
            <div class="stat">
              <span class="num">{{ detail.payments.length }}</span><span class="label">资金流水</span>
            </div>
            <div class="stat">
              <span class="num">{{ detail.invoices.length }}</span><span class="label">发票</span>
            </div>
            <div class="stat">
              <span class="num">{{ detail.approvals.length }}</span><span class="label">审批记录</span>
            </div>
            <div class="stat" :class="{ danger: detail.anomaly_count > 0 }">
              <span class="num">{{ detail.anomaly_count }}</span><span class="label">关联异常</span>
            </div>
          </div>

          <!-- 单据明细 Tabs -->
          <el-tabs v-model="activeTab" class="doc-tabs">
            <el-tab-pane :label="`报关单 (${detail.declarations.length})`" name="customs">
              <el-table v-if="detail.declarations.length" :data="detail.declarations" border size="small">
                <el-table-column prop="declaration_no" label="报关单号" min-width="150" show-overflow-tooltip />
                <el-table-column prop="customs_date" label="报关日期" width="112" align="center" />
                <el-table-column label="方向" width="80" align="center">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.direction === 'export' ? 'success' : 'warning'" effect="plain">
                      {{ declDirection(row.direction) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="trade_country" label="贸易国别" width="110" />
                <el-table-column label="申报金额" width="140" align="right">
                  <template #default="{ row }">
                    <span class="num">{{ formatAmount(row.declaration_amount) }} {{ row.customs_currency }}</span>
                  </template>
                </el-table-column>
              </el-table>
              <el-empty v-else :image-size="60" description="无报关单记录" />
            </el-tab-pane>

            <el-tab-pane :label="`物流 (${detail.logistics.length})`" name="logistics">
              <el-table v-if="detail.logistics.length" :data="detail.logistics" border size="small">
                <el-table-column prop="shipment_no" label="提单号" min-width="150" show-overflow-tooltip />
                <el-table-column prop="origin_port" label="起运港" min-width="110" show-overflow-tooltip />
                <el-table-column prop="dest_port" label="目的港" min-width="110" show-overflow-tooltip />
                <el-table-column prop="ship_date" label="发运日期" width="112" align="center" />
                <el-table-column prop="arrival_date" label="到港日期" width="112" align="center" />
                <el-table-column prop="transport_mode" label="运输方式" width="100" align="center" />
              </el-table>
              <el-empty v-else :image-size="60" description="无物流记录" />
            </el-tab-pane>

            <el-tab-pane :label="`资金流水 (${detail.payments.length})`" name="payments">
              <el-table v-if="detail.payments.length" :data="detail.payments" border size="small">
                <el-table-column prop="payment_no" label="流水号" min-width="150" show-overflow-tooltip />
                <el-table-column prop="payment_date" label="收付日期" width="112" align="center" />
                <el-table-column label="方向" width="80" align="center">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.direction === 'receive' ? 'success' : 'warning'" effect="plain">
                      {{ payDirection(row.direction) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="payer_name" label="付款方" min-width="130" show-overflow-tooltip />
                <el-table-column prop="payee_name" label="收款方" min-width="130" show-overflow-tooltip />
                <el-table-column label="金额" width="140" align="right">
                  <template #default="{ row }">
                    <span class="num">{{ formatAmount(row.amount) }} {{ row.currency }}</span>
                  </template>
                </el-table-column>
                <el-table-column prop="payment_method" label="支付方式" width="100" align="center" />
              </el-table>
              <el-empty v-else :image-size="60" description="无资金流水（可能缺付款/收款记录）" />
            </el-tab-pane>

            <el-tab-pane :label="`发票 (${detail.invoices.length})`" name="invoices">
              <el-table v-if="detail.invoices.length" :data="detail.invoices" border size="small">
                <el-table-column prop="invoice_no" label="发票号" min-width="150" show-overflow-tooltip />
                <el-table-column prop="issue_date" label="开票日期" width="112" align="center" />
                <el-table-column prop="issuer_name" label="开票方" min-width="130" show-overflow-tooltip />
                <el-table-column prop="receiver_name" label="受票方" min-width="130" show-overflow-tooltip />
                <el-table-column label="不含税金额" width="130" align="right">
                  <template #default="{ row }"><span class="num">{{ formatAmount(row.amount) }}</span></template>
                </el-table-column>
                <el-table-column label="税额" width="110" align="right">
                  <template #default="{ row }"><span class="num">{{ formatAmount(row.tax_amount ?? 0) }}</span></template>
                </el-table-column>
                <el-table-column label="含税合计" width="130" align="right">
                  <template #default="{ row }">
                    <span class="num strong">{{ formatAmount(row.total_amount) }}</span>
                  </template>
                </el-table-column>
              </el-table>
              <el-empty v-else :image-size="60" description="无发票记录" />
            </el-tab-pane>

            <el-tab-pane :label="`审批流转 (${detail.approvals.length})`" name="approvals">
              <el-table v-if="detail.approvals.length" :data="detail.approvals" border size="small">
                <el-table-column prop="approval_type" label="审批类型" min-width="120" />
                <el-table-column prop="approver" label="审批人" width="100" align="center" />
                <el-table-column prop="approve_date" label="审批日期" width="112" align="center" />
                <el-table-column label="决策" width="90" align="center">
                  <template #default="{ row }">
                    <el-tag size="small" :type="decisionTag(row.decision)" effect="plain">
                      {{ decisionLabel(row.decision) }}
                    </el-tag>
                  </template>
                </el-table-column>
                <el-table-column prop="remark" label="备注" min-width="200" show-overflow-tooltip />
              </el-table>
              <el-empty v-else :image-size="60" description="无审批记录（可能审批留痕缺失）" />
            </el-tab-pane>
          </el-tabs>
        </template>

        <el-empty v-else-if="!detailLoading" :image-size="80" description="交易详情加载失败" />
      </div>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Delete, Refresh, Search, View } from '@element-plus/icons-vue'

import {
  deleteTransaction,
  getTransactionDetails,
  getTransactionExceptions,
  listTransactions,
  type TransactionAnomalyItem,
  type TransactionDetailsData,
  type TransactionListItem,
  type TransactionListParams,
} from '@/api/transactions'
import {
  STATUS_OPTIONS,
  riskLabelOf,
  riskTagOf,
  statusTagOf,
} from '@/constants/enums'

const router = useRouter()

// ---------- 列表状态 ----------
const keyword = ref('')
const rows = ref<TransactionListItem[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const loading = ref(false)

// ---------- 抽屉状态 ----------
const excVisible = ref(false)
const excLoading = ref(false)
const excTarget = ref<TransactionListItem | null>(null)
const excItems = ref<TransactionAnomalyItem[]>([])

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailTarget = ref<TransactionListItem | null>(null)
const detail = ref<TransactionDetailsData | null>(null)
const activeTab = ref('customs')

// ---------- 展示辅助 ----------
const amountFormatter = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

function formatAmount(value: number): string {
  return amountFormatter.format(value ?? 0)
}

function formatDateTime(value?: string | null): string {
  if (!value) return '-'
  return value.replace('T', ' ').slice(0, 16)
}

function statusLabel(status: string): string {
  return STATUS_OPTIONS.find((o) => o.value === status)?.label ?? status
}

const CONTRACT_APPROVAL_LABELS: Record<string, string> = {
  approved: '已审批',
  pending: '待审批',
  rejected: '已驳回',
}

function contractApprovalLabel(status: string): string {
  return CONTRACT_APPROVAL_LABELS[status] ?? status
}

function contractApprovalTag(status: string): 'success' | 'warning' | 'danger' | 'info' {
  if (status === 'approved') return 'success'
  if (status === 'pending') return 'warning'
  if (status === 'rejected') return 'danger'
  return 'info'
}

function declDirection(direction?: string | null): string {
  if (direction === 'import') return '进口'
  if (direction === 'export') return '出口'
  return direction || '-'
}

function payDirection(direction: string): string {
  if (direction === 'receive') return '收款'
  if (direction === 'pay') return '付款'
  return direction || '-'
}

function decisionLabel(decision?: string | null): string {
  if (decision === 'approve') return '通过'
  if (decision === 'reject') return '驳回'
  return decision || '-'
}

function decisionTag(decision?: string | null): 'success' | 'danger' | 'info' {
  if (decision === 'approve') return 'success'
  if (decision === 'reject') return 'danger'
  return 'info'
}

/** 抽屉顶部风险分布文案 */
const riskSummary = ref('')
function refreshRiskSummary(items: TransactionAnomalyItem[]): void {
  const high = items.filter((i) => i.risk_level === 'HIGH').length
  const medium = items.filter((i) => i.risk_level === 'MEDIUM').length
  const low = items.filter((i) => i.risk_level === 'LOW').length
  riskSummary.value = [
    high ? `高风险 ${high}` : '',
    medium ? `中风险 ${medium}` : '',
    low ? `低风险 ${low}` : '',
  ].filter(Boolean).join(' / ')
}

// ---------- 列表查询 ----------
function buildParams(): TransactionListParams {
  return {
    keyword: keyword.value.trim() || undefined,
    page: page.value,
    page_size: pageSize.value,
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const data = await listTransactions(buildParams())
    rows.value = data.items ?? []
    total.value = data.total ?? 0
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    loading.value = false
  }
}

function search(): void {
  page.value = 1
  load()
}

function reset(): void {
  keyword.value = ''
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

// ---------- 穿透：关联异常 ----------
async function openExceptions(row: TransactionListItem): Promise<void> {
  excTarget.value = row
  excItems.value = []
  riskSummary.value = ''
  excVisible.value = true
  excLoading.value = true
  try {
    const data = await getTransactionExceptions(row.id)
    excItems.value = data.items ?? []
    refreshRiskSummary(excItems.value)
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    excLoading.value = false
  }
}

function goException(id: number): void {
  excVisible.value = false
  router.push(`/exceptions/${id}`)
}

// ---------- 穿透：交易全貌 ----------
async function openDetails(row: TransactionListItem): Promise<void> {
  detailTarget.value = row
  detail.value = null
  activeTab.value = 'customs'
  detailVisible.value = true
  detailLoading.value = true
  try {
    detail.value = await getTransactionDetails(row.id)
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    detailLoading.value = false
  }
}

// ---------- 删除 ----------
async function handleDelete(row: TransactionListItem): Promise<void> {
  const extra = row.anomaly_count > 0 ? '，并清理该交易已产生的异常记录' : ''
  try {
    await ElMessageBox.confirm(
      `确定删除合同 ${row.contract_no}（交易号 ${row.transaction_id || '-'}）？${extra}。`
        + '删除后该合同将从台账隐藏，原始数据仍保留（软删除）；'
        + '报关、收付等其他单据需在数据导入页按 Tab 清空。',
      '删除确认',
      {
        type: 'warning',
        confirmButtonText: '删除',
        cancelButtonText: '取消',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return // 用户取消
  }

  try {
    const data = await deleteTransaction(row.id)
    ElMessage.success(
      data.deleted_anomalies > 0
        ? `已删除 ${data.contract_no}，并清理异常 ${data.deleted_anomalies} 条`
        : `已删除 ${data.contract_no}`,
    )
    // 删掉当前页最后一条时回退一页，避免停在空页
    if (rows.value.length === 1 && page.value > 1) page.value -= 1
    load()
  } catch {
    // 错误提示由 request 拦截器统一处理
  }
}

onMounted(load)
</script>

<style scoped>
.transaction-page { max-width: 1500px; }

.filter-card { margin-bottom: 16px; }
.filter-form :deep(.el-form-item) { margin-bottom: 10px; }

.w-320 { width: 320px; }

.table-card { margin-bottom: 16px; }
.table-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}
.table-head .total { color: #909399; font-size: 13px; font-weight: 400; }

.contract-cell { display: flex; flex-direction: column; line-height: 1.4; }
.contract-cell .txn { color: #909399; font-size: 12px; }

.amount { font-variant-numeric: tabular-nums; }
.no-anomaly { color: #c0c4cc; }

.ops { display: flex; align-items: center; justify-content: center; gap: 4px; }

/* 可点击的异常 Tag */
.anomaly-tag { cursor: pointer; transition: transform .15s ease, box-shadow .15s ease; }
.anomaly-tag:hover { transform: translateY(-1px); box-shadow: 0 2px 6px rgba(245, 108, 108, .45); }

.pager { display: flex; justify-content: flex-end; margin-top: 16px; }

/* ---------- 抽屉 ---------- */
.drawer-body { min-height: 180px; }

.drawer-summary {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  padding: 10px 12px;
  background: #fef0f0;
  border-left: 3px solid #f56c6c;
  border-radius: 4px;
}
.drawer-summary .sub { color: #606266; font-size: 13px; }

.rule-cell { display: flex; flex-direction: column; line-height: 1.4; }
.rule-cell .rule-name { font-weight: 600; }
.rule-cell .rule-code { color: #909399; font-size: 12px; }

.section-title {
  font-weight: 600;
  font-size: 15px;
  color: #303133;
  padding-left: 8px;
  border-left: 3px solid #409eff;
  margin: 4px 0 12px;
}

.contract-desc { margin-bottom: 16px; }
.contract-desc :deep(.el-descriptions__label) { width: 108px; color: #606266; }
.num { font-variant-numeric: tabular-nums; }
.num.strong { font-weight: 600; }

.doc-stats {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 18px;
}
.doc-stats .stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 10px 6px;
  background: #f5f7fa;
  border-radius: 6px;
  border: 1px solid #ebeef5;
}
.doc-stats .stat .num { font-size: 20px; font-weight: 600; color: #303133; }
.doc-stats .stat .label { font-size: 12px; color: #909399; margin-top: 2px; }
.doc-stats .stat.danger { background: #fef0f0; border-color: #fde2e2; }
.doc-stats .stat.danger .num { color: #f56c6c; }

.doc-tabs :deep(.el-tabs__header) { margin-bottom: 12px; }
.doc-tabs :deep(.el-table) { width: 100%; }

/* 窄屏适配 */
@media (max-width: 900px) {
  .w-320 { width: 100%; }
  .transaction-page :deep(.el-form--inline .el-form-item) { display: block; margin-right: 0; }
  .contract-cell .txn { display: none; }
  .doc-stats { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .contract-desc :deep(.el-descriptions__body .el-descriptions__table) { table-layout: fixed; }
}
</style>
