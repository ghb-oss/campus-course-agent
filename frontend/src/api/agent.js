import request from '@/utils/request'
import { getToken } from '@/utils/auth'

export function chatApi(data) {
  return request({ url: '/api/agent/chat', method: 'post', data })
}

/**
 * SSE 流式对话：fetch + ReadableStream 解析 event/data。
 * callbacks: onStatus(text), onTool(tool), onToken(text), onDone(payload), onError(err)
 */
export async function chatStreamApi(data, callbacks = {}, signal) {
  const base = import.meta.env.VITE_API_BASE_URL || ''
  const response = await fetch(`${base}/api/agent/chat/stream`, {
    method: 'post',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${getToken() || ''}`
    },
    body: JSON.stringify(data),
    signal
  })
  if (!response.ok || !response.body) {
    throw new Error(`请求失败（${response.status}）`)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() || ''
    for (const block of blocks) {
      let event = 'message'
      let dataText = ''
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        if (line.startsWith('data:')) dataText += line.slice(5).trim()
      }
      if (!dataText) continue
      let payload = {}
      try {
        payload = JSON.parse(dataText)
      } catch {
        payload = { content: dataText }
      }
      if (event === 'status') callbacks.onStatus?.(payload.content || '')
      else if (event === 'tool') callbacks.onTool?.(payload)
      else if (event === 'token') callbacks.onToken?.(payload.content || '')
      else if (event === 'done') callbacks.onDone?.(payload)
      else if (event === 'error') callbacks.onError?.(new Error(payload.content || '对话失败'))
    }
  }
}
