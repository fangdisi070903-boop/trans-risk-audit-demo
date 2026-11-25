<!--
  src/App.vue —— 根组件，只放 <router-view>
-->
<template>
  <router-view />
</template>

<script setup lang="ts">
// 根组件无需额外逻辑
</script>

<style>
html, body, #app {
  height: 100%;
  margin: 0;
  padding: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
}
</style>
