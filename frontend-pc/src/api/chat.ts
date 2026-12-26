// AI 助手对话 API（SSE 流式，不走 axios，需手动处理 token 与 401）
import api from './index'

export interface ChatStreamHandlers {
  onToolCall?: (name: string, args: Record<string, unknown>) => void
  onAnswer?: (content: string) => void
  onError?: (message: string) => void
}

function handleAuthError() {
  // 对齐 api/index.ts 拦截器的 401 处理
  localStorage.removeItem('token')
  localStorage.removeItem('user')
  window.dispatchEvent(new Event('auth:logout'))
  window.dispatchEvent(new Event('auth:showLogin'))
}

/**
 * 发送一条消息，SSE 接收 tool_call / answer / error 事件
 */
export async function streamChat(
  message: string,
  handlers: ChatStreamHandlers,
  signal?: AbortSignal
): Promise<void> {
  const token = localStorage.getItem('token')
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify({ message }),
    signal
  })

  // 建流前的标准 HTTP 错误（401/400/422 等）
  if (!res.ok) {
    let msg = `请求失败（${res.status}）`
    try {
      const body = await res.json()
      msg = body.msg || body.detail || msg
    } catch {
      // 非 JSON 响应，用默认文案
    }
    if (res.status === 401 || res.status === 403) {
      handleAuthError()
    }
    throw new Error(msg)
  }

  const reader = res.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    // SSE 按 \n\n 分帧
    let idx: number
    while ((idx = buffer.indexOf('\n\n')) !== -1) {
      const frame = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      dispatchFrame(frame, handlers)
    }
  }
}

function dispatchFrame(frame: string, handlers: ChatStreamHandlers) {
  let event = 'message'
  let data = ''
  for (const line of frame.split('\n')) {
    if (line.startsWith('event: ')) event = line.slice(7)
    else if (line.startsWith('data: ')) data += line.slice(6)
  }
  if (!data) return
  let payload: any
  try {
    payload = JSON.parse(data)
  } catch {
    return
  }
  if (event === 'tool_call') {
    handlers.onToolCall?.(payload.name || '', payload.arguments || {})
  } else if (event === 'answer') {
    handlers.onAnswer?.(payload.content || '')
  } else if (event === 'error') {
    handlers.onError?.(payload.message || '未知错误')
  }
}

/** 清空会话（走现有 axios 实例） */
export function resetChat(): Promise<void> {
  return api.post('/chat/reset')
}
