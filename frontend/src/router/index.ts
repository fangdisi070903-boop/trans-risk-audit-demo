/**
 * src/router/index.ts
 * 路由表（先只放 /dashboard 占位首页，后续页面陆续加）
 * 严格对齐 PROJECT_CONTEXT.md §7.1 路由总表
 */
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    redirect: '/dashboard',
    children: [
      {
        path: 'dashboard',
        name: 'Dashboard',
        component: () => import('@/views/Dashboard.vue'),
        meta: { title: '统计看板', icon: 'DataLine' },
      },
      // ---------- 占位路由（页面后续开发） ----------
      { path: 'transactions',     name: 'Transactions',     component: () => import('@/views/TransactionList.vue'), meta: { title: '交易查询',   icon: 'Tickets' } },
      { path: 'transactions/:id', name: 'TransactionDetail',component: () => import('@/views/_Placeholder.vue'), meta: { title: '交易详情',   hidden: true } },
      { path: 'import',           name: 'Import',           component: () => import('@/views/ImportView.vue'),    meta: { title: '数据导入',   icon: 'UploadFilled' } },
      { path: 'rules',            name: 'Rules',            component: () => import('@/views/RuleLibrary.vue'),  meta: { title: '规则库',     icon: 'Setting' } },
      { path: 'detection',        name: 'Detection',        component: () => import('@/views/Detection.vue'),    meta: { title: '检测执行',   icon: 'Cpu' } },
      { path: 'exceptions',       name: 'Exceptions',       component: () => import('@/views/ExceptionList.vue'), meta: { title: '异常清单',   icon: 'Warning' } },
      { path: 'exceptions/:id',   name: 'ExceptionDetail',  component: () => import('@/views/ExceptionDetail.vue'), meta: { title: '异常详情',   hidden: true } },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/dashboard',
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 标题守卫
router.afterEach((to) => {
  const title = (to.meta?.title as string) || '交易风险审计检测系统'
  document.title = `${title} - 交易风险审计检测系统`
})

export default router
