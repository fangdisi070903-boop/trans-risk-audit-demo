<!--
  src/views/RuleLibrary.vue
  规则库页 /rules
  ------------------------------------------------------------
  表格：编号 / 名称 / 维度 / 风险等级 / 阈值 / 启用状态 / 操作
  能力：启用与禁用（PATCH /rules/{id}）、修改阈值（threshold_json 合并更新）
  展开行：规则说明、建议核查动作、检测函数、阈值明细
-->
<template>
  <div v-loading="loading" class="rule-page">
    <!-- 页头 -->
    <div class="page-head">
      <div>
        <h1>规则库</h1>
        <p>12 条硬规则 · 六类固定维度 · 修改即时生效并写入审计日志</p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="loadRules">刷新</el-button>
    </div>

    <el-card shadow="never" class="table-card">
      <template #header>
        <div class="card-head">
          <span>规则清单</span>
          <span class="count">共 {{ rules.length }} 条</span>
        </div>
      </template>

      <el-table :data="rules" row-key="id" border stripe>
        <!-- 展开行：规则说明 -->
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="expand-box">
              <el-descriptions :column="2" border size="small">
                <el-descriptions-item label="规则说明" :span="2">
                  {{ row.description || '暂无规则说明' }}
                </el-descriptions-item>
                <el-descriptions-item label="建议核查动作" :span="2">
                  {{ row.suggestion || '暂无建议动作' }}
                </el-descriptions-item>
                <el-descriptions-item label="检测函数">{{ row.handler_class }}</el-descriptions-item>
                <el-descriptions-item label="规则编号">{{ row.rule_code }}</el-descriptions-item>
                <el-descriptions-item label="规则 ID">{{ row.id }}</el-descriptions-item>
              </el-descriptions>

              <div class="threshold-line">
                <span class="threshold-label">阈值配置：</span>
                <template v-if="thresholdEntries(row).length">
                  <el-tag
                    v-for="entry in thresholdEntries(row)"
                    :key="entry.key"
                    size="small"
                    effect="plain"
                    class="threshold-tag"
                  >
                    {{ entry.label }} = {{ entry.value }}
                  </el-tag>
                </template>
                <span v-else class="muted">无额外阈值</span>
              </div>
            </div>
          </template>
        </el-table-column>

        <el-table-column v-if="showCode" prop="rule_code" label="编号" width="170" show-overflow-tooltip />
        <el-table-column prop="rule_name" label="名称" min-width="150" show-overflow-tooltip />

        <el-table-column label="维度" width="100">
          <template #default="{ row }">
            <el-tag size="small" type="info" effect="plain">{{ row.category_label }}</el-tag>
          </template>
        </el-table-column>

        <el-table-column label="风险等级" width="92">
          <template #default="{ row }">
            <el-tag size="small" effect="dark" :type="riskTagOf(row.risk_level)">
              {{ riskLabelOf(row.risk_level) }}
            </el-tag>
          </template>
        </el-table-column>

        <el-table-column label="阈值" min-width="200">
          <template #default="{ row }">
            <div v-if="thresholdEntries(row).length" class="threshold-tags">
              <el-tag
                v-for="entry in thresholdEntries(row)"
                :key="entry.key"
                size="small"
                effect="plain"
              >
                {{ entry.label }}: {{ entry.value }}
              </el-tag>
            </div>
            <span v-else class="muted">—</span>
          </template>
        </el-table-column>

        <el-table-column label="启用状态" width="100" align="center">
          <template #default="{ row }">
            <el-switch
              :model-value="row.enabled"
              :loading="!!toggling[row.id]"
              :disabled="!!toggling[row.id]"
              inline-prompt
              active-text="启用"
              inactive-text="停用"
              @change="(val: boolean | string | number) => toggleRule(row, Boolean(val))"
            />
          </template>
        </el-table-column>

        <el-table-column label="操作" :width="isNarrow ? 100 : 110" :fixed="isNarrow ? false : 'right'">
          <template #default="{ row }">
            <el-button link type="primary" @click="openThreshold(row)">修改阈值</el-button>
          </template>
        </el-table-column>

        <template #empty>
          <el-empty :image-size="70" description="暂无规则" />
        </template>
      </el-table>
    </el-card>

    <!-- 阈值编辑弹窗 -->
    <el-dialog
      v-model="dialogVisible"
      title="修改阈值"
      width="min(780px, 92vw)"
      :close-on-click-modal="false"
      destroy-on-close
    >
      <div v-if="editingRule" class="dialog-head">
        <div class="dialog-rule">{{ editingRule.rule_code }} · {{ editingRule.rule_name }}</div>
        <div class="muted">后端按合并语义更新：只覆盖提交的参数，未提交的 key 保持原值</div>
      </div>

      <el-table :data="thresholdRows" border size="small" class="threshold-table">
        <el-table-column label="参数名" min-width="210">
          <template #default="{ row }">
            <el-input
              v-model="row.key"
              :disabled="!row.isNew"
              placeholder="如 min_gap_days"
            />
          </template>
        </el-table-column>

        <el-table-column label="类型" width="130">
          <template #default="{ row }">
            <el-select
              v-model="row.type"
              :disabled="!row.isNew"
              @change="(val: string) => onTypeChange(row, val)"
            >
              <el-option label="数值" value="number" />
              <el-option label="开关" value="boolean" />
              <el-option label="文本" value="string" />
            </el-select>
          </template>
        </el-table-column>

        <el-table-column label="阈值" min-width="230">
          <template #default="{ row }">
            <el-input-number
              v-if="row.type === 'number'"
              :model-value="Number(row.valueText)"
              :controls="false"
              style="width: 100%"
              @update:model-value="(val: number | null | undefined) => (row.valueText = val == null ? '' : String(val))"
            />
            <el-select
              v-else-if="row.type === 'boolean'"
              v-model="row.valueText"
              style="width: 100%"
            >
              <el-option label="开启" value="true" />
              <el-option label="关闭" value="false" />
            </el-select>
            <el-input v-else v-model="row.valueText" placeholder="文本值" />
          </template>
        </el-table-column>

        <el-table-column v-if="hasNewRow" label="操作" width="80" align="center">
          <template #default="{ row }">
            <el-button v-if="row.isNew" link type="danger" @click="removeRow(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="dialog-actions">
        <el-button @click="addRow">新增参数</el-button>
        <div class="right">
          <el-button :disabled="saving" @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" :loading="saving" @click="saveThresholds">保存</el-button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'

import { listRules, updateRule, type RuleItem } from '@/api/rules'
import { THRESHOLD_LABELS, riskLabelOf, riskTagOf } from '@/constants/enums'
import { useViewportWidth } from '@/utils/viewport'

type ThresholdType = 'number' | 'boolean' | 'string'

interface ThresholdRow {
  key: string
  type: ThresholdType
  valueText: string
  isNew: boolean
}

// ---------- 状态 ----------
const viewportWidth = useViewportWidth()
// 窄屏隐藏编号列（展开行内仍可见），避免横向溢出
const showCode = computed(() => viewportWidth.value >= 1280)
const isNarrow = computed(() => viewportWidth.value < 1100)

const rules = ref<RuleItem[]>([])
const loading = ref(false)
const toggling = reactive<Record<number, boolean>>({})

const dialogVisible = ref(false)
const editingRule = ref<RuleItem | null>(null)
const thresholdRows = ref<ThresholdRow[]>([])
const saving = ref(false)

const hasNewRow = computed(() => thresholdRows.value.some((row) => row.isNew))

// ---------- 展示辅助 ----------
function formatThreshold(value: unknown): string {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'boolean') return value ? '开启' : '关闭'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function thresholdEntries(rule: RuleItem): { key: string; label: string; value: string }[] {
  const map = rule.threshold_json ?? {}
  return Object.entries(map).map(([key, value]) => ({
    key,
    label: THRESHOLD_LABELS[key] || key,
    value: formatThreshold(value),
  }))
}

// ---------- 加载 / 启停 ----------
async function loadRules(): Promise<void> {
  loading.value = true
  try {
    rules.value = await listRules()
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    loading.value = false
  }
}

async function toggleRule(rule: RuleItem, enabled: boolean): Promise<void> {
  if (toggling[rule.id]) return
  toggling[rule.id] = true
  try {
    const updated = await updateRule(rule.id, { enabled })
    rule.enabled = updated.enabled
    ElMessage.success(`规则「${rule.rule_name}」已${updated.enabled ? '启用' : '停用'}`)
  } catch {
    // 失败时保持原状态：el-switch 使用 model-value 单向绑定，不会自行翻转
  } finally {
    delete toggling[rule.id]
  }
}

// ---------- 阈值编辑 ----------
function openThreshold(rule: RuleItem): void {
  editingRule.value = rule
  thresholdRows.value = Object.entries(rule.threshold_json ?? {}).map(([key, value]): ThresholdRow => {
    if (typeof value === 'boolean') {
      return { key, type: 'boolean', valueText: value ? 'true' : 'false', isNew: false }
    }
    if (typeof value === 'number') {
      return { key, type: 'number', valueText: String(value), isNew: false }
    }
    return {
      key,
      type: 'string',
      valueText: typeof value === 'object' ? JSON.stringify(value) : String(value),
      isNew: false,
    }
  })
  dialogVisible.value = true
}

function addRow(): void {
  thresholdRows.value.push({ key: '', type: 'number', valueText: '0', isNew: true })
}

function removeRow(row: ThresholdRow): void {
  thresholdRows.value = thresholdRows.value.filter((item) => item !== row)
}

function onTypeChange(row: ThresholdRow, val: unknown): void {
  row.type = String(val) as ThresholdType
  row.valueText = row.type === 'boolean' ? 'false' : row.type === 'number' ? '0' : ''
}

async function saveThresholds(): Promise<void> {
  if (!editingRule.value) return

  const payload: Record<string, unknown> = {}
  const seen = new Set<string>()

  for (const row of thresholdRows.value) {
    const key = row.key.trim()
    if (!key) {
      ElMessage.warning('参数名不能为空')
      return
    }
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) {
      ElMessage.warning(`参数名非法：${key}（仅允许字母、数字、下划线，且不能以数字开头）`)
      return
    }
    if (seen.has(key)) {
      ElMessage.warning(`参数名重复：${key}`)
      return
    }
    seen.add(key)

    if (row.type === 'number') {
      const num = Number(row.valueText)
      if (row.valueText === '' || !Number.isFinite(num)) {
        ElMessage.warning(`参数 ${key} 需要合法数值`)
        return
      }
      payload[key] = num
    } else if (row.type === 'boolean') {
      payload[key] = row.valueText === 'true'
    } else {
      payload[key] = row.valueText
    }
  }

  if (!Object.keys(payload).length) {
    ElMessage.warning('请至少保留一个阈值参数')
    return
  }

  saving.value = true
  try {
    await updateRule(editingRule.value.id, { threshold_json: payload })
    ElMessage.success(`规则「${editingRule.value.rule_name}」阈值已更新`)
    dialogVisible.value = false
    await loadRules()
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    saving.value = false
  }
}

onMounted(loadRules)
</script>

<style scoped>
.rule-page { max-width: 1400px; }

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 18px;
}
.page-head h1 { margin: 0 0 6px; font-size: 22px; color: #1f2d3d; }
.page-head p { margin: 0; color: #8492a6; font-size: 13px; }

.table-card { margin-bottom: 16px; }
.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
  color: #1f2d3d;
}
.card-head .count { color: #909399; font-size: 12px; font-weight: 400; }

.expand-box { padding: 8px 16px 12px; }
.threshold-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 12px;
}
.threshold-label { color: #606266; font-size: 13px; }
.threshold-tags { display: flex; flex-wrap: wrap; gap: 4px; }
.threshold-tag { margin-right: 0; }

.muted { color: #a0a6ad; font-size: 12px; }

.dialog-head { margin-bottom: 14px; }
.dialog-rule { font-weight: 600; color: #1f2d3d; margin-bottom: 4px; }

.threshold-table { margin-bottom: 12px; }
.dialog-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 6px;
}
.dialog-actions .right { display: flex; gap: 8px; }
</style>
