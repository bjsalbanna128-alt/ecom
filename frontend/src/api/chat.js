import { ElMessage } from 'element-plus'
import router from '@/router'
import { getToken, logout } from '@/utils/auth'

const BASE_URL = import.meta.env.VITE_API_BASE_URL || ''

/**
 * 解析一条 SSE 事件文本
 * 形如：
 *   event:token
 *   data:{"content":"你好"}
 *
 * JSON 解析失败时返回 null（丢弃该段，不断流）
 */
function parseEvent(raw) {
  const lines = raw.split('\n')
  let event = 'message'
  const dataLines = []

  for (const line of lines) {
    if (line.startsWith('event:')) {
      event = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      // SSE 规范：冒号后若有一个空格则去掉
      dataLines.push(line.slice(5).replace(/^ /, ''))
    }
  }

  if (!dataLines.length) return null

  try {
    return { event, data: JSON.parse(dataLines.join('\n')) }
  } catch {
    return null
  }
}

/**
 * 流式对话（SSE）—— 回调式封装
 *
 * 用法：
 *   chatStream(question, { onStatus, onToken, onError, onDone, onFinish }).run()
 *
 * onFinish 无论成功、业务错误、401 还是网络异常都会触发一次，用于统一收尾。
 *
 * @param {string} question 用户问题
 * @param {Object} [handlers]
 * @param {(message: string, payload: Object) => void} [handlers.onStatus] 过程状态
 * @param {(content: string, payload: Object) => void} [handlers.onToken] 增量正文
 * @param {(message: string, payload: Object) => void} [handlers.onError] 业务错误
 * @param {(payload: Object) => void} [handlers.onDone] 结束事件，payload.result 为结构化查询结果
 * @param {() => void} [handlers.onFinish] 收尾（必触发一次）
 * @returns {{ run: (options?: { signal?: AbortSignal }) => Promise<void> }}
 */
export function chatStream(question, handlers = {}) {
  const { onStatus, onToken, onError, onDone, onFinish } = handlers

  const run = async ({ signal } = {}) => {
    try {
      await streamChat({ question, signal }, (event, data) => {
        if (event === 'status') {
          onStatus?.(data?.message || '', data)
        } else if (event === 'token') {
          onToken?.(data?.content ?? '', data)
        } else if (event === 'error') {
          onError?.(data?.message || '', data)
        } else if (event === 'done') {
          onDone?.(data)
        }
      })
    } catch {
      // 网络异常等已由 streamChat 内部提示，这里只保证收尾一定会执行
    } finally {
      onFinish?.()
    }
  }

  return { run }
}

/**
 * 流式对话（SSE）
 *
 * 不走 axios 拦截器，因此 401 需要在此单独处理。
 *
 * @param {Object} payload
 * @param {string} payload.question 用户问题
 * @param {AbortSignal} [payload.signal] 用于中断请求
 * @param {(event: string, data: Object) => void} onEvent 每解析出一条事件触发一次
 */
export async function streamChat({ question, signal }, onEvent) {
  const token = getToken()

  let response
  try {
    response = await fetch(`${BASE_URL}/api/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
        ...(token ? { Authorization: `Bearer ${token}` } : {})
      },
      body: JSON.stringify({ question }),
      signal
    })
  } catch (err) {
    // 主动中断不算异常
    if (err?.name === 'AbortError') return
    ElMessage.error('网络异常，请检查后端服务')
    throw err
  }

  // fetch 不经过 axios 拦截器，HTTP 401 单独处理
  if (response.status === 401) {
    ElMessage.error('登录状态已失效，请重新登录')
    logout()
    router.push('/login')
    return
  }

  if (!response.ok || !response.body) {
    ElMessage.error(`请求失败（${response.status}）`)
    return
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatch = (chunk) => {
    const raw = chunk.trim()
    if (!raw) return
    const parsed = parseEvent(raw)
    if (parsed) onEvent?.(parsed.event, parsed.data)
  }

  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')

      // 按空行切分：一条事件 = event 行 + data 行 + 空行
      let index = buffer.indexOf('\n\n')
      while (index !== -1) {
        dispatch(buffer.slice(0, index))
        buffer = buffer.slice(index + 2)
        index = buffer.indexOf('\n\n')
      }
    }

    // 处理结尾可能残留的最后一段
    dispatch(buffer)
  } finally {
    reader.releaseLock()
  }
}
