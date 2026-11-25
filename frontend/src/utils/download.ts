/**
 * src/utils/download.ts
 * 文件流下载辅助：解析 Content-Disposition + 触发浏览器保存。
 */

/** 优先解析 RFC 5987 的 filename*，回退 filename="..." */
export function parseFilename(disposition?: string, fallback = 'download.xlsx'): string {
  if (!disposition) return fallback

  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i)
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim())
    } catch {
      return utf8Match[1]
    }
  }

  const asciiMatch = disposition.match(/filename="?([^";]+)"?/i)
  return asciiMatch?.[1]?.trim() || fallback
}

/** 创建临时 <a> 保存 Blob */
export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

/** 本地时间戳：YYYYMMDD_HHMMSS */
export function timestampName(prefix: string, ext = 'xlsx'): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  const ts = `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`
  return `${prefix}_${ts}.${ext}`
}
