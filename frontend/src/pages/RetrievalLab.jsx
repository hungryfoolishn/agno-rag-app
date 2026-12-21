import React, { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { di } from '../services/di.js'
import { Empty, Loading, StatusTag, Table, useToast } from '../components/ui.jsx'

export default function RetrievalLab() {
  const toast = useToast()
  const [cfg, setCfg] = useState(null)
  const [docs, setDocs] = useState([])
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState('')
  const [topK, setTopK] = useState(5)
  const [running, setRunning] = useState(false)
  const [native, setNative] = useState(null)
  const [enhanced, setEnhanced] = useState(null)
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    Promise.all([di.retrievalConfig(), di.documents()])
      .then(([c, d]) => { setCfg(c); setMode(c.default_mode); setDocs(d) })
      .catch((e) => toast(e.message, 'error'))
  }, [])

  async function run(compare = false) {
    if (!query.trim()) return
    setRunning(true)
    const t0 = performance.now()
    try {
      const kbIds = [...new Set(docs.map((d) => d.knowledge_base_id))]
      const enh = await di.search({ query, mode, kb_ids: kbIds, top_k: topK })
      setEnhanced(enh)
      if (compare) {
        const nat = await di.search({ query, mode: 'native', kb_ids: kbIds, top_k: topK })
        setNative(nat)
      } else {
        setNative(null)
      }
      setElapsed(Math.round(performance.now() - t0))
    } catch (e) {
      toast('检索失败: ' + e.message, 'error')
    } finally {
      setRunning(false)
    }
  }

  if (!cfg) return <Loading />

  return (
    <div className="di-page">
      <div className="di-page-head">
        <h2>检索验证 Lab</h2>
        <span className="muted">默认模式: {cfg.default_mode} · 索引: <StatusTag status={cfg.index_ready ? 'READY' : 'PENDING'} /></span>
      </div>
      <div className="di-card">
        <div className="actions" style={{ flexWrap: 'wrap' }}>
          <input className="lab-query" placeholder="输入自然语言问题，如：设备最大吞吐量是多少" value={query}
                 onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && run(true)} style={{ flex: 1, minWidth: 260 }} />
          <select value={mode} onChange={(e) => setMode(e.target.value)}>
            {cfg.modes.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
          <label className="muted">TopK
            <input type="number" min="1" max="10" value={topK} onChange={(e) => setTopK(Number(e.target.value))} style={{ width: 55 }} />
          </label>
          <button className="btn" onClick={() => run(false)} disabled={running}>🔍 检索</button>
          <button className="btn primary" onClick={() => run(true)} disabled={running}>⚖️ 对照检索</button>
        </div>
        <p className="muted small">
          权重: {Object.entries(cfg.channel_weights || {}).map(([k, v]) => `${k}=${v}`).join(' · ')}
          （分数为排序参考，不等于业务正确率；WeKnora 内部 BM25/RRF 原始分项: NOT_OBSERVABLE）
        </p>
      </div>

      {enhanced && (
        <>
          <div className="lab-columns">
            <div className="lab-col">
              <h3>原始 WeKnora 检索 {native ? '' : <span className="muted">（未执行）</span>}</h3>
              {native ? <ResultPanel r={native} docs={docs} /> : <Empty text="点击「对照检索」执行原始检索" />}
            </div>
            <div className="lab-col">
              <h3>增强检索（{enhanced.plan?.effective_mode}）</h3>
              <ResultPanel r={enhanced} docs={docs} />
            </div>
          </div>
          <div className="di-card">
            <h4>诊断信息</h4>
            <div className="muted small">
              总耗时 {elapsed}ms（文档级 {enhanced.elapsed_ms?.doc_ms}ms + 正文 {enhanced.elapsed_ms?.content_ms}ms）·
              通道: {(enhanced.diagnostics?.channels_used || []).join(', ') || '—'} ·
              通道跳过: {Object.entries(enhanced.diagnostics?.channel_skipped || {}).map(([k, v]) => `${k}(${v})`).join(', ') || '无'} ·
              候选 {enhanced.diagnostics?.doc_candidates_considered} · 越界丢弃 {enhanced.diagnostics?.scope_violation_dropped} ·
              降级: {enhanced.diagnostics?.degraded_reason || '无'}
              {enhanced.diagnostics?.weknora_calls?.length > 0 && (
                <details><summary>API 调用摘要</summary>
                  <pre>{JSON.stringify(enhanced.diagnostics.weknora_calls, null, 1)}</pre>
                </details>
              )}
            </div>
          </div>
        </>
      )}
      {!enhanced && !running && <Empty text="输入问题开始验证。左侧原始检索 / 右侧增强检索对照展示。" />}
    </div>
  )
}

function ResultPanel({ r, docs }) {
  const docName = (kid) => docs.find((d) => d.knowledge_id === kid)?.title || kid?.slice(0, 8) + '…'
  const docId = (kid) => docs.find((d) => d.knowledge_id === kid)?.document_id
  return (
    <>
      <p>状态: <StatusTag status={r.status} /></p>
      <h4>文档级候选</h4>
      <Table rowKey={(c) => c.knowledge_id + c.rank} rows={r.plan?.candidates || []} empty="无候选文档"
        columns={[
          { key: 'rank', title: '#', width: 36 },
          { key: 'title', title: '文档', render: (c) => {
            const did = docId(c.knowledge_id)
            return did ? <Link className="doc-link" to={`/di/documents/${did}`}>{c.title}</Link> : c.title
          }},
          { key: 'score', title: '得分', width: 70, render: (c) => c.score?.toFixed(4) },
          { key: 'chan', title: '通道排名', width: 130, render: (c) =>
            Object.entries(c.channel_ranks || {}).map(([k, v]) => `${k[0]}:${v}`).join(' ') || '—' },
          { key: 'reasons', title: '命中原因', render: (c) => (c.reasons || []).join('；') || '—' },
        ]} />
      <h4>正文证据（最终引用）</h4>
      {(r.evidences || []).map((ev) => (
        <div key={ev.chunk_id} className="evidence-card">
          <div className="evidence-head">[{ev.citation_no}] {ev.knowledge_title || docName(ev.knowledge_id)} · score {ev.score?.toFixed(3)}
            {' '}match_type: {ev.match_type ?? '—'}</div>
          <pre className="preview">{ev.content.slice(0, 300)}</pre>
        </div>
      ))}
      {!r.evidences?.length && <span className="muted">无正文证据</span>}
    </>
  )
}
