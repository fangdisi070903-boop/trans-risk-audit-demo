<!--
  src/components/BaseChart.vue
  轻量 ECharts 包装：初始化、option 更新、容器尺寸自适应、卸载销毁。
-->
<template>
  <div ref="chartEl" class="base-chart" :style="{ height }" />
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'
import type { ECharts, EChartsOption } from 'echarts'

const props = withDefaults(
  defineProps<{
    option: EChartsOption
    height?: string
  }>(),
  { height: '300px' },
)

const chartEl = ref<HTMLDivElement | null>(null)
let chart: ECharts | null = null
let observer: ResizeObserver | null = null

// 容器有实际尺寸后再 init，避免 0×0 初始化告警
function ensureChart(): void {
  if (chart || !chartEl.value) return
  const el = chartEl.value
  if (el.clientWidth === 0 || el.clientHeight === 0) return
  chart = echarts.init(el)
  chart.setOption(props.option)
}

onMounted(() => {
  if (!chartEl.value) return
  observer = new ResizeObserver(() => {
    if (!chart) ensureChart()
    else chart.resize()
  })
  observer.observe(chartEl.value)
  nextTick(ensureChart)
})

watch(
  () => props.option,
  (option) => chart?.setOption(option, true),
  { deep: true },
)

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.base-chart { width: 100%; }
</style>
