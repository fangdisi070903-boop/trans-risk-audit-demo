<!--
  src/views/_Placeholder.vue
  所有尚未开发的路由统一跳这里，避免 router 空组件报错。
-->
<template>
  <div class="placeholder">
    <el-result
      icon="info"
      :title="`「${title}」模块待开发`"
      sub-title="骨架已就绪，后端 API 和前端组件将按 PROJECT_CONTEXT.md 逐步补齐"
    >
      <template #extra>
        <el-button type="primary" @click="$router.push('/dashboard')">返回看板</el-button>
      </template>
    </el-result>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const title = computed(() => (route.meta?.title as string) || '该页面')
</script>

<style scoped>
.placeholder {
  background: #fff;
  border-radius: 8px;
  padding: 60px 0;
}
</style>
