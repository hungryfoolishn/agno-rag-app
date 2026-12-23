import { get, post, patch, del } from './client.js'

export const studio = {
  context: () => get('/api/studio/context'),
  runs: (sessionId, limit = 50) =>
    get(`/api/studio/runs?limit=${limit}${sessionId ? `&session_id=${sessionId}` : ''}`),
  run: (runId) => get(`/api/studio/runs/${runId}`),
  messageContext: (messageId, sessionId) =>
    get(`/api/studio/messages/${messageId}/context?session_id=${sessionId}`),
  docPreview: (docId) => get(`/api/studio/documents/${docId}/preview`),
  traces: (limit = 20, sessionId) =>
    get(`/api/studio/traces?limit=${limit}&name=chat${sessionId ? `&session_id=${sessionId}` : ''}`),
  trace: (traceId, deep = false) => get(`/api/studio/traces/${traceId}?deep=${deep}`),
  issues: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v)).toString()
    return get('/api/studio/issues' + (q ? `?${q}` : ''))
  },
  issue: (id) => get(`/api/studio/issues/${id}`),
  createIssue: (body) => post('/api/studio/issues', body),
  patchIssue: (id, body) => patch(`/api/studio/issues/${id}`, body),
  validateIssue: (id, body) => post(`/api/studio/issues/${id}/validate`, body),
  issueTypes: () => get('/api/studio/issue-types'),
}

export const chat = {
  sessions: () => get('/api/sessions'),
  messages: (sid) => get(`/api/sessions/${sid}/messages`),
  deleteSession: (sid) => del(`/api/sessions/${sid}`),
  renameSession: (sid, title) => post(`/api/sessions/${sid}/rename`, { title }),
}

