import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { di } from '../services/di.js'
import { Empty, Loading, Modal, StatusTag, Table, Field, useToast } from '../components/ui.jsx'

export default function KnowledgeAssets() {
  const nav = useNavigate()
  const toast = useToast()
  const [docs, setDocs] = useState(null)
  const [profiles, setProfiles] = useState({})
  const [syncing, setSyncing] = useState(false)
  const [q, setQ] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [kbFilter, setKbFilter] = useState('')
  const [bootstrapping, setBootstrapping] = useState(false)

  async function load() {
    try {
      const [docs, syncSt] = await Promise.all([di.documents(true), di.syncStatus()])
      setDocs(docs)
      const profs = {}
      await Promise.all(docs.map(async (d) => {
        try {
          const p = await di.profile(d.document_id)
          profs[d.document_id] = p
        } catch { profs[d.document_id] = null }
      }))
      setProfiles(profs)
      if (!syncSt.last_sync_at) {
        toast('尚未同步 WeKnora 文档，请点击「同步 WeKnora」', 'info')
      }
    } catch (e) {
      toast('加载失败: ' + e.message, 'error')
      setDocs([])
    }
  }

  useEffect(() => { load() }, [])

  async function doSync() {
    setSyncing(true)
    try {
      const stats = await di.sync()
      toast(`同步完成：新增 ${stats.created}，更新 ${stats.updated}，无变化 ${stats.unchanged}`, 'success')
      await load()
    } catch (e) {
      toast('同步失败: ' + e.message, 'error')
    } finally {
      setSyncing(false)
    }
  }

  async function doBootstrap() {
    setBootstrapping(true)
    try {
      await di.bootstrap()
      toast('初始化完成（已建表/模板/默认范围）', 'success')
    } catch (e) {
      toast('初始化失败: ' + e.message, 'error')
    } finally {
      setBootstrapping(false)
    }
  }

  const kbs = useMemo(() => [...new Set((docs || []).map((d) => d.knowledge_base_id))], [docs])

  const rows = useMemo(() => (docs || []).filter((d) => {
    if (q && !(d.title || '').toLowerCase().includes(q.toLowerCase())) return false
    if (kbFilter && d.knowledge_base_id !== kbFilter) return false
    if (statusFilter && d.enable_status !== statusFilter) return false
    return true
  }), [docs, q, kbFilter, statusFilter])

  if (docs === null) return <Loading />

  return (
    <div className="di-page">
      <div className="di-page-head">
        <h2>知识资产</h2>
        <div className="actions">
          <button className="btn ghost" onClick={doBootstrap} disabled={bootstrapping}>
            {bootstrapping ? '初始化中…' : '⚙️ 系统初始化'}
          </button>
          <button className="btn primary" onClick={doSync} disabled={syncing}>
            {syncing ? '同步中…' : '🔄 同步 WeKnora'}
          </button>
        </div>
      </div>

      <div className="di-filters">
        <input placeholder="搜索文档名称…" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={kbFilter} onChange={(e) => setKbFilter(e.target.value)}>
          <option value="">全部知识库</option>
          {kbs.map((k) => <option key={k} value={k}>{k.slice(0, 8)}…</option>)}
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">全部状态</option>
          <option value="enabled">已启用</option>
          <option value="disabled">已停用</option>
        </select>
        <span className="muted">共 {rows.length} 份文档</span>
      </div>

      <Table
        rowKey={(r) => r.document_id}
        empty="没有文档。点击「同步 WeKnora」导入文档目录。"
        rows={rows}
        columns={[
          { key: 'title', title: '文档名称', render: (r) => (
            <a className="doc-link" onClick={() => nav(`/di/documents/${r.document_id}`)}>{r.title}</a>
          )},
          { key: 'kb', title: '知识库', render: (r) => <span className="muted">{r.knowledge_base_id.slice(0, 8)}…</span> },
          { key: 'profile_status', title: '描述状态', render: (r) => {
            const p = profiles[r.document_id]
            return <StatusTag status={p?.status || 'NOT_CREATED'} />
          }},
          { key: 'source_status', title: '原文状态', render: (r) => {
            const p = profiles[r.document_id]
            return p?.source_status && p.source_status !== 'OK'
              ? <StatusTag status={p.source_status} /> : <span className="muted">正常</span>
          }},
          { key: 'kw', title: '关键词数', render: (r) => (profiles[r.document_id]?.keywords || []).length },
          { key: 'parse', title: '解析', render: (r) => <StatusTag status={r.parse_status} /> },
          { key: 'enable', title: '启用', render: (r) => <StatusTag status={r.enable_status} /> },
          { key: 'ver', title: '发布版本', render: (r) => {
            const p = profiles[r.document_id]
            return p?.version_no ? `v${p.version_no}` : <span className="muted">—</span>
          }},
          { key: 'missing', title: '', render: (r) => r.missing_since
            ? <StatusTag status="DELETED" prefix="源文档已消失" /> : null },
        ]}
      />
    </div>
  )
}
