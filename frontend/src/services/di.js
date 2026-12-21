// Document Intelligence API client
const BASE = '/api/di'
const TOKEN = localStorage.getItem('di_token') || ''

async function req(path, options = {}) {
  const resp = await fetch(BASE + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-DI-Token': TOKEN,
      ...(options.headers || {}),
    },
  })
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`
    try {
      const body = await resp.json()
      msg = body.detail || msg
    } catch { /* ignore */ }
    throw new Error(msg)
  }
  return resp.json()
}

const get = (p) => req(p)
const post = (p, body) => req(p, { method: 'POST', body: body ? JSON.stringify(body) : undefined })
const put = (p, body) => req(p, { method: 'PUT', body: JSON.stringify(body) })
const del = (p) => req(p, { method: 'DELETE' })

export const di = {
  bootstrap: () => post('/bootstrap'),
  sync: (kbIds) => post('/sync' + (kbIds ? `?kb_ids=${kbIds.join(',')}` : '')),
  syncStatus: () => get('/sync/status'),
  documents: (includeMissing) => get('/documents' + (includeMissing ? '?include_missing=true' : '')),

  profile: (docId) => get(`/profiles/${docId}`),
  saveProfile: (docId, profile, base) => put(`/profiles/${docId}?base_updated_at=${encodeURIComponent(base || '')}`, { profile }),
  sections: (docId) => get(`/profiles/${docId}/sections`),
  refreshSections: (docId) => post(`/profiles/${docId}/sections`),

  categories: () => get('/categories'),
  createCategory: (c) => post('/categories', { category: c }),
  updateCategory: (id, c) => put(`/categories/${id}`, { category: c }),
  deleteCategory: (id) => del(`/categories/${id}`),

  entities: (scope) => get('/entities' + (scope ? `?scope=${scope}` : '')),
  createEntity: (e) => post('/entities', { entity: e }),
  updateEntity: (id, e) => put(`/entities/${id}`, { entity: e }),
  deleteEntity: (id) => del(`/entities/${id}`),
  addAlias: (id, alias) => post(`/entities/${id}/aliases`, { alias }),
  removeAlias: (aliasId) => del(`/entities/aliases/${aliasId}`),

  keywords: () => get('/keywords'),
  createKeyword: (k) => post('/keywords', { keyword: k }),
  updateKeyword: (id, k) => put(`/keywords/${id}`, { keyword: k }),
  deleteKeyword: (id) => del(`/keywords/${id}`),

  questions: (docId) => get(`/documents/${docId}/questions`),
  createQuestion: (docId, q) => post(`/documents/${docId}/questions`, { question: q }),
  updateQuestion: (id, q) => put(`/questions/${id}`, { question: q }),
  deleteQuestion: (id) => del(`/questions/${id}`),
  batchEnableQuestions: (ids, enabled) => post('/questions/batch-enable', { ids, enabled }),

  attrTemplates: () => get('/attribute-templates'),
  createTemplate: (t) => post('/attribute-templates', { template: t }),
  addDefinition: (tid, d) => post(`/attribute-templates/${tid}/definitions`, { definition: d }),
  setDocAttributes: (docId, values) => put(`/documents/${docId}/attributes`, { values }),

  publish: (docId, base) => post(`/profiles/${docId}/publish`, { base_updated_at: base || null }),
  rollback: (docId, versionNo) => post(`/profiles/${docId}/rollback`, { target_version_no: versionNo }),
  disable: (docId) => post(`/profiles/${docId}/disable`),
  versions: (docId) => get(`/profiles/${docId}/versions`),
  versionDiff: (docId, v1, v2) => get(`/profiles/${docId}/versions/diff?v1=${v1}&v2=${v2}`),
  buildIndex: () => post('/index/build'),

  enrich: (docId) => post('/enrichment/generate', { document_id: docId }),

  retrievalConfig: () => get('/retrieval/config'),
  search: (body) => post('/retrieval/search', body),
}
