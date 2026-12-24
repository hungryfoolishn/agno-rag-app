// 统一 API client（V2）：错误结构化、超时、无凭据
const TOKEN_KEY = 'di_token'

export function setAdminToken(t) { localStorage.setItem(TOKEN_KEY, t || '') }
export function getAdminToken() { return localStorage.getItem(TOKEN_KEY) || '' }

export async function request(path, options = {}) {
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), options.timeoutMs || 60000)
  try {
    const resp = await fetch(path, {
      ...options,
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/json',
        'X-DI-Token': getAdminToken(),
        ...(options.headers || {}),
      },
    })
    if (!resp.ok) {
      let msg = `HTTP ${resp.status}`
      try { msg = (await resp.json()).detail || msg } catch { /* ignore */ }
      const err = new Error(msg)
      err.status = resp.status
      throw err
    }
    return resp.json()
  } finally {
    clearTimeout(timeout)
  }
}

export const get = (p) => request(p)
export const post = (p, body, opts) => request(p, { method: 'POST', body: body !== undefined ? JSON.stringify(body) : undefined, ...opts })
export const put = (p, body) => request(p, { method: 'PUT', body: JSON.stringify(body) })
export const patch = (p, body) => request(p, { method: 'PATCH', body: JSON.stringify(body) })
export const del = (p) => request(p, { method: 'DELETE' })

/** SSE 流式对话（新事件协议，见 V2 06 文档） */
export async function chatStream({ sessionId, message, ragEnabled, onEvent, signal, ...options }) {
  const resp = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, session_id: sessionId, rag_enabled: ragEnabled, retrieval: options.retrieval }),
    signal,
  })
  if (!resp.ok || !resp.body) throw new Error(`后端返回 ${resp.status}`)
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    const parts = buf.split('\n\n')
    buf = parts.pop()
    for (const part of parts) {
      const line = part.trim()
      if (!line.startsWith('data:')) continue
      try { onEvent(JSON.parse(line.slice(5).trim())) } catch { /* 忽略不完整事件 */ }
    }
  }
}
