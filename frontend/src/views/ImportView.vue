<!--
  src/views/ImportView.vue
  数据导入页 /import
  ------------------------------------------------------------
  六个 Tab（合同 / 报关 / 物流 / 资金 / 发票 / 审批），每个 Tab 支持：
    1) 下载对应模板（GET /import/template/{data_type}）
    2) 拖拽/选择 Excel 或 CSV 并上传（POST /import/{data_type}）
    3) 展示导入统计、导入任务ID / 审计日志ID
    4) 展示失败行（行号 / 字段 / 原因）并分页
-->
<template>
  <div class="import-page">
    <!-- 页头 -->
    <el-card shadow="never" class="page-head">
      <div class="head">
        <div>
          <h2>数据导入</h2>
          <p>按业务类型下载模板 → 填写 → 上传 Excel / CSV，系统自动校验、落库并记录导入审计。</p>
        </div>
        <el-tag type="info" effect="plain">当前：{{ activeLabel }}</el-tag>
      </div>
    </el-card>

    <!-- Tab + 上传区 -->
    <el-card shadow="never" class="tabs-card">
      <el-tabs v-model="activeType" @tab-change="handleTabChange">
        <el-tab-pane
          v-for="tab in TABS"
          :key="tab.value"
          :label="tab.label"
          :name="tab.value"
        />
      </el-tabs>

      <div class="toolbar">
        <el-button :icon="Download" :loading="templateLoading" @click="handleDownloadTemplate">
          下载「{{ activeLabel }}」模板
        </el-button>
        <el-popconfirm
          :title="clearTip"
          :width="300"
          confirm-button-text="清空"
          cancel-button-text="取消"
          confirm-button-type="danger"
          @confirm="handleClearData"
        >
          <template #reference>
            <el-button type="danger" plain :icon="Delete" :loading="clearing" :disabled="uploading">
              清空当前数据
            </el-button>
          </template>
        </el-popconfirm>
        <span class="tip">支持 .xlsx / .xls / .csv，单文件 ≤ 20MB</span>
      </div>

      <el-upload
        class="uploader"
        drag
        :auto-upload="false"
        :show-file-list="false"
        :accept="ACCEPT"
        :disabled="uploading"
        :on-change="handleFileChange"
      >
        <el-icon class="el-icon--upload"><UploadFilled /></el-icon>
        <div class="el-upload__text">将 Excel / CSV 拖到此处，或 <em>点击选择文件</em></div>
      </el-upload>

      <div v-if="selectedFile" class="file-row">
        <el-icon><Document /></el-icon>
        <span class="file-name">{{ selectedFile.name }}</span>
        <span class="file-size">{{ prettySize(selectedFile.size) }}</span>
        <el-button link type="danger" :disabled="uploading" @click="clearFile">移除</el-button>
      </div>

      <div class="actions">
        <el-button
          type="primary"
          :icon="Upload"
          :loading="uploading"
          :disabled="!selectedFile"
          @click="handleUpload"
        >
          开始导入
        </el-button>
        <el-button :disabled="uploading || !result" @click="resetResult">清空结果</el-button>
      </div>
    </el-card>

    <!-- 导入结果 -->
    <el-card v-if="result" shadow="never" class="result-card">
      <template #header>
        <div class="result-head">
          <span>导入结果</span>
          <el-tag :type="result.error_count ? 'warning' : 'success'" effect="dark">
            {{ result.error_count ? '部分成功' : '全部成功' }}
          </el-tag>
        </div>
      </template>

      <el-alert
        v-if="result.error_count"
        type="warning"
        :closable="false"
        show-icon
        :title="`共 ${result.row_count} 行，成功 ${result.success_count} 行，失败 ${result.error_count} 行；失败行见下表，修正后可重新上传。`"
      />
      <el-alert
        v-else
        type="success"
        :closable="false"
        show-icon
        :title="`共 ${result.row_count} 行，全部导入成功。`"
      />

      <el-descriptions :column="3" border class="result-desc">
        <el-descriptions-item label="数据类型">{{ labelOf(result.data_type) }}</el-descriptions-item>
        <el-descriptions-item label="落库表">{{ result.db_table }}</el-descriptions-item>
        <el-descriptions-item label="文件名">{{ result.file_name }}</el-descriptions-item>
        <el-descriptions-item label="总行数">{{ result.row_count }}</el-descriptions-item>
        <el-descriptions-item label="成功行数">{{ result.success_count }}</el-descriptions-item>
        <el-descriptions-item label="失败行数">{{ result.error_count }}</el-descriptions-item>
        <el-descriptions-item label="跳过行数">{{ result.skipped }}</el-descriptions-item>
        <el-descriptions-item label="导入任务ID">{{ result.import_task_id ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="审计日志ID">{{ result.audit_log_id ?? '-' }}</el-descriptions-item>
      </el-descriptions>

      <template v-if="result.errors.length">
        <h4 class="err-title">失败行明细（{{ result.errors.length }} 条）</h4>
        <el-table :data="pagedErrors" border size="small" max-height="360">
          <el-table-column prop="row_num" label="Excel 行号" width="110" />
          <el-table-column prop="field" label="字段" width="220" />
          <el-table-column prop="reason" label="失败原因" min-width="320" show-overflow-tooltip />
        </el-table>
        <div v-if="result.errors.length > ERROR_PAGE_SIZE" class="err-pager">
          <el-pagination
            v-model:current-page="errorPage"
            small
            background
            layout="prev, pager, next"
            :page-size="ERROR_PAGE_SIZE"
            :total="result.errors.length"
          />
        </div>
      </template>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, type UploadFile } from 'element-plus'
import { Delete, Document, Download, Upload, UploadFilled } from '@element-plus/icons-vue'

import {
  clearData,
  downloadTemplate,
  uploadExcel,
  type DataType,
  type ImportResultData,
} from '@/api/import'
import { saveBlob } from '@/utils/download'

// ---------- 六个业务 Tab ----------
const TABS: { value: DataType; label: string }[] = [
  { value: 'contract', label: '合同' },
  { value: 'customs', label: '报关' },
  { value: 'logistics', label: '物流' },
  { value: 'payment', label: '资金' },
  { value: 'invoice', label: '发票' },
  { value: 'approval', label: '审批' },
]

const ACCEPT = '.xlsx,.xls,.csv'
const MAX_SIZE = 20 * 1024 * 1024
const ERROR_PAGE_SIZE = 10

const activeType = ref<DataType>('contract')
const activeLabel = computed(() => TABS.find((t) => t.value === activeType.value)?.label ?? '')

const templateLoading = ref(false)
const uploading = ref(false)
const clearing = ref(false)
const selectedFile = ref<File | null>(null)
const result = ref<ImportResultData | null>(null)
const errorPage = ref(1)

// 清空确认文案：合同会连带清理派生异常，提前告知
const clearTip = computed(() =>
  activeType.value === 'contract'
    ? '确定清空「合同」表全部数据？此操作不可撤销，并会连带清理这些交易已产生的异常记录。'
    : `确定清空「${activeLabel.value}」表全部数据？此操作不可撤销。`,
)

const pagedErrors = computed(() => {
  const start = (errorPage.value - 1) * ERROR_PAGE_SIZE
  return (result.value?.errors ?? []).slice(start, start + ERROR_PAGE_SIZE)
})

function labelOf(value: string): string {
  return TABS.find((t) => t.value === value)?.label ?? value
}

function handleTabChange(): void {
  clearFile()
  resetResult()
}

function handleFileChange(uploadFile: UploadFile): void {
  const raw = uploadFile.raw
  if (!raw) return

  const ext = raw.name.toLowerCase().split('.').pop() ?? ''
  if (!['xlsx', 'xls', 'csv'].includes(ext)) {
    ElMessage.warning('仅支持 .xlsx / .xls / .csv 文件')
    return
  }
  if (raw.size > MAX_SIZE) {
    ElMessage.warning('文件不能超过 20MB')
    return
  }

  selectedFile.value = raw
  resetResult()
}

function clearFile(): void {
  selectedFile.value = null
}

function resetResult(): void {
  result.value = null
  errorPage.value = 1
}

function prettySize(size: number): string {
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(size / 1024))} KB`
}

async function handleDownloadTemplate(): Promise<void> {
  templateLoading.value = true
  try {
    const { blob, filename } = await downloadTemplate(activeType.value)
    saveBlob(blob, filename)
    ElMessage.success('模板已开始下载')
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    templateLoading.value = false
  }
}

async function handleClearData(): Promise<void> {
  clearing.value = true
  try {
    const data = await clearData(activeType.value)
    const extra = data.deleted_anomalies ? `，连带清理异常 ${data.deleted_anomalies} 条` : ''
    ElMessage.success(`已清空「${activeLabel.value}」表：${data.deleted_rows} 行${extra}`)
    resetResult()
    clearFile()
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    clearing.value = false
  }
}

async function handleUpload(): Promise<void> {
  if (!selectedFile.value) return
  uploading.value = true
  try {
    const data = await uploadExcel(activeType.value, selectedFile.value)
    result.value = data
    errorPage.value = 1
    if (data.error_count === 0) {
      ElMessage.success(`导入成功：${data.success_count} 行`)
    } else {
      ElMessage.warning(`导入完成：成功 ${data.success_count} 行，失败 ${data.error_count} 行`)
    }
  } catch {
    // 错误提示由 request 拦截器统一处理
  } finally {
    uploading.value = false
  }
}
</script>

<style scoped>
.import-page { max-width: 1100px; }

.page-head { margin-bottom: 16px; }
.head { display: flex; align-items: center; justify-content: space-between; }
.head h2 { margin: 0 0 6px; font-size: 20px; color: #1f2d3d; }
.head p { margin: 0; color: #5a6b7f; font-size: 13px; }

.tabs-card { margin-bottom: 16px; }
.toolbar { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; }
.tip { color: #909399; font-size: 12px; }

.uploader { width: 100%; }
.uploader :deep(.el-upload-dragger) { padding: 28px 0; }

.file-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding: 8px 12px;
  background: #f5f7fa;
  border-radius: 4px;
  color: #303133;
}
.file-name { font-weight: 600; }
.file-size { color: #909399; font-size: 12px; }

.actions { margin-top: 16px; }

.result-card { margin-bottom: 16px; }
.result-head { display: flex; align-items: center; justify-content: space-between; }
.result-desc { margin-top: 16px; }

.err-title { margin: 18px 0 10px; font-size: 14px; color: #303133; }
.err-pager { display: flex; justify-content: flex-end; margin-top: 10px; }
</style>
