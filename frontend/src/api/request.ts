/**
 * src/api/request.ts
 * 全局唯一 axios 实例 —— 禁止页面直接 import axios，一律从这里派生。
 * 统一职责：
 *   1) 注入 baseURL / 超时
 *   2) 解包后端 { code, message, msg, data } 统一响应
 *   3) 统一错误提示（优先取 detail / message / msg）
 *   4) 文件下载（responseType='blob'）返回完整 AxiosResponse，便于读取文件名
 */
import axios, { AxiosError, type AxiosInstance, type InternalAxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export const request: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  timeout: 30_000,
})

// ---------- 请求拦截 ----------
request.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    // 后续若加 token / X-Operator 在这里注入
    return config
  },
  (err) => Promise.reject(err),
)

// ---------- 响应拦截 ----------
request.interceptors.response.use(
  (resp) => {
    // 文件流：保留完整响应，供 API 层读取 Content-Disposition
    if (resp.config.responseType === 'blob') {
      return resp
    }

    // 后端统一响应：{ code, message, msg, data }
    const body = resp.data
    if (body && typeof body === 'object' && 'code' in body) {
      if (body.code !== 0) {
        ElMessage.error(body.message || body.msg || `后端错误 code=${body.code}`)
        return Promise.reject(new Error(body.message || body.msg))
      }
      return body.data
    }
    // 后端直接返回对象（如 /health），不包 code
    return body
  },
  async (err: AxiosError) => {
    const status = err.response?.status
    let msg = err.message

    const data: any = err.response?.data

    // 文件流接口报错时，错误体仍是 JSON Blob，需要先读出来
    if (data instanceof Blob) {
      try {
        const text = await data.text()
        const body = JSON.parse(text)
        msg = body.message || body.msg || body.detail || msg
      } catch {
        // 非 JSON 错误体，忽略
      }
    } else if (data && typeof data === 'object') {
      msg = (data as any).message || (data as any).msg || (data as any).detail || msg
    } else if (typeof data === 'string' && data) {
      msg = data
    }

    ElMessage.error(status ? `请求失败（HTTP ${status}）：${msg}` : `请求失败：${msg}`)
    return Promise.reject(new Error(msg))
  },
)
