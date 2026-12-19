const BASE = '/api'

export async function fetchConfig() {
  const r = await fetch(`${BASE}/config`)
  return r.json()
}

export async function fetchSessions() {
  const r = await fetch(`${BASE}/sessions`)
  return r.json()
}

export async function fetchMessages(sessionId) {
  const r = await fetch(`${BASE}/sessions/${sessionId}/messages`)
  return r.json()
}

export async function deleteSession(sessionId) {
  await fetch(`${BASE}/sessions/${sessionId}`, { method: 'DELETE' })
}

/** 流式对话；onEvent 回调收到解析后的 JSON 事件 */
export async function chatStream({ sessionId, message, ragEnabled, onEvent, signal }) {
  const resp = await fetch(`${BASE}/chat/stream`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      session_id: sessionId,
      rag_enabled: ragEnabled,
    }),
    signal,
  })
  if (!resp.ok || !resp.body) {
    throw new Error(`后端返回 ${resp.status}`)
  }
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
      try {
        onEvent(JSON.parse(line.slice(5).trim()))
      } catch {
        /* 忽略不完整事件 */
      }
    }
  }
}
