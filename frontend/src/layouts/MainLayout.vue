<!--
  src/layouts/MainLayout.vue
  全局布局：左侧菜单 + 顶部栏 + <router-view> 主体
  菜单严格对应 PROJECT_CONTEXT.md §7.1 路由总表
-->
<template>
  <el-container class="app-container">
    <!-- 侧边栏 -->
    <el-aside :width="asideWidth" class="app-aside">
      <div class="logo" :class="{ collapsed }">
        <el-icon :size="22" color="#fff"><Warning /></el-icon>
        <span v-if="!collapsed">TradeAudit</span>
      </div>
      <el-menu
        :default-active="activeMenu"
        class="app-menu"
        :collapse="collapsed"
        :collapse-transition="false"
        background-color="#001529"
        text-color="#rgba(255,255,255,0.75)"
        active-text-color="#fff"
        router
      >
        <el-menu-item
          v-for="item in visibleMenus"
          :key="item.path"
          :index="item.path.startsWith('/') ? item.path : `/${item.path}`"
        >
          <el-icon><component :is="item.meta.icon" /></el-icon>
          <span>{{ item.meta.title }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <!-- 主内容 -->
    <el-container>
      <el-header class="app-header">
        <div class="header-title">{{ currentTitle }}</div>
        <div class="header-right">
          <el-tag size="small" type="success">Demo v0.1</el-tag>
        </div>
      </el-header>

      <el-main class="app-main">
        <router-view v-slot="{ Component }">
          <transition name="fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import { useViewportWidth } from '@/utils/viewport'

const route = useRoute()
const viewportWidth = useViewportWidth()

// 窄屏收窄侧边栏，≤900px 折叠为图标菜单
const collapsed = computed(() => viewportWidth.value < 900)
const asideWidth = computed(() => {
  if (collapsed.value) return '64px'
  return viewportWidth.value < 1280 ? '168px' : '220px'
})

// 只显示 meta.hidden !== true 的路由；统一收敛为带 meta 的类型，避免模板里 meta 可能为空
const visibleMenus = computed(() =>
  (route.matched[0]?.children ?? [])
    .filter((r) => !r.meta?.hidden)
    .map((r) => ({
      path: r.path,
      meta: {
        icon: String(r.meta?.icon ?? ''),
        title: String(r.meta?.title ?? ''),
      },
    })),
)

// /exceptions/1 时仍高亮 /exceptions
const activeMenu = computed(() => {
  const first = route.path.split('/').filter(Boolean)[0]
  return first ? `/${first}` : '/dashboard'
})
const currentTitle = computed(() => (route.meta?.title as string) || '交易风险审计检测系统')
</script>

<style scoped>
.app-container { height: 100vh; }

.app-aside {
  background: #001529;
  color: #fff;
  display: flex;
  flex-direction: column;
}
.logo {
  height: 56px;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 20px;
  font-size: 16px;
  font-weight: 600;
  border-bottom: 1px solid rgba(255,255,255,0.08);
}
.logo.collapsed { padding: 0; justify-content: center; }
.app-menu { border-right: none; flex: 1; }
.app-menu:not(.el-menu--collapse) { width: 100%; }

.app-header {
  background: #fff;
  border-bottom: 1px solid #ebeef5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
  height: 56px;
}
.header-title { font-size: 16px; font-weight: 600; color: #303133; }

.app-main {
  background: #f5f7fa;
  padding: 20px;
  overflow-y: auto;
  overflow-x: hidden;
}

@media (max-width: 900px) {
  .app-main { padding: 12px; }
}

.fade-enter-active, .fade-leave-active { transition: opacity 0.18s ease; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
