/**
 * src/utils/viewport.ts
 * 轻量视口宽度响应式封装：页面用于窄屏列裁剪 / 布局收窄。
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'

export function useViewportWidth() {
  const width = ref(typeof window === 'undefined' ? 1440 : window.innerWidth)

  const onResize = (): void => {
    width.value = window.innerWidth
  }

  onMounted(() => window.addEventListener('resize', onResize))
  onBeforeUnmount(() => window.removeEventListener('resize', onResize))

  return width
}
