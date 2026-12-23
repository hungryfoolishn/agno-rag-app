import React, { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Input, Select, Space, Spin, Table, Tag, Typography, message } from 'antd'
import { studio } from '../../services/studio.js'
import { di } from '../../services/di.js'

/** 检索实验室：业务验证模式 / 技术调试模式 + 三种对比（A native vs profile, B 发布 vs 草稿, C 历史 vs 当前） */
export default function RetrievalLabPage() {
  const [params] = useSearchParams()
  const nav = useNavigate()
  const toast = message
  const { data: ctx } = useQuery({ queryKey: ['studio-context'], queryFn: studio.context })
  const { data: docs = [] } = useQuery({ queryKey: ['di-documents'], queryFn: () => di.documents(true) })
  const [query, setQuery] = useState(params.get('q') || '')
  const [mode, setMode] = useState(params.get('mode') || 'profile_scoped')
  const [topK, setTopK] = useState(5)
  const [view, setView] = useState('business')  // business | tech
  const [running, setRunning] = useState(false)
  const [results, setResults] = useState({})    // {label: result}
  const [compare, setCompare] = useState(null)  // {left:{label,r}, right:{label,r}}
  const [fromRun, setFromRun] = useState(null)  // 历史快照对比基准

  useEffect(() => {
    const runId = params.get('run')
    if (runId) {
      studio.run(runId).then((r) => {
        setFromRun(r)
        setQuery(r.original_query || '')
      }).catch(() => message.error('历史快照加载失败'))
    }
  }, [])

  async function exec(label, body) {
    const r = await studio.search ? null : null
    return r
  }

  async function run(modeOverride, label, draftPreview = false) {
    if (!query.trim()) return
    setRunning(true)
    try {
      const kbIds = [...new Set(docs.map((d) => d.knowledge_base_id))]
      const r = await fetch('/api/di/retrieval/search', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query, mode: modeOverride, kb_ids: kbIds, top_k: topK, draft_preview: draftPreview }),
      }).then((x) => x.json())
      setResults((old) => ({ ...old, [label]: r }))
      return r
    } catch (e) { toast.error('检索失败: ' + e.message) }
    finally { setRunning(false) }
  }

  async function runSingle() { await run(mode, `当前(${mode})`) }
  async function compareA() {
    await run('native', 'Native')
    await run('profile_scoped', 'Profile Scoped')
    setCompare({ left: { label: 'Native（原始基线）', key: 'Native' }, right: { label: 'Profile Scoped（文档级增强）', key: 'Profile Scoped' } })
  }
  async function compareB() {
    await run(mode, '当前发布版本')
    await run(mode, '当前草稿版本', true)
    setCompare({ left: { label: '当前发布版本', key: '当前发布版本' }, right: { label: '当前草稿预览（不污染正式检索）', key: '当前草稿版本' } })
  }
  async function compareC() {
    if (!fromRun) { toast.warning('需从 Chat 执行过程页携带历史快照进入'); return }
    const cur = await run(mode, '当前重新执行')
    setCompare({ left: { label: `历史执行快照（${fromRun.effective_mode || '-'}）`, snapshot: fromRun }, right: { label: '当前重新执行', key: '当前重新执行' } })
  }

  const kbName = (kid) => docs.find((d) => d.knowledge_id === kid)?.title || kid?.slice(0, 8) + '…'

  function ResultBlock({ label, r, snapshot }) {
    if (snapshot) {
      return (
        <>
          <Typography.Text type="secondary">历史执行（不可变快照）：模式 {snapshot.effective_mode} · 状态 {snapshot.status}</Typography.Text>
          <Table rowKey={(x) => x.rank} size="small" style={{ marginTop: 8 }} pagination={false}
                 dataSource={(snapshot.candidates || []).slice(0, 5)}
                 columns={[{ title: '#', dataIndex: 'rank', width: 40 },
                           { title: '文档', dataIndex: 'title' },
                           { title: '得分', dataIndex: 'score', width: 90, render: (v) => (v ?? 0).toFixed(4) }]} />
          <Typography.Text strong style={{ display: 'block', margin: '10px 0 6px' }}>当时证据</Typography.Text>
          {(snapshot.evidences || []).map((e) => (
            <div key={e.chunk_id} className="evidence-v2">
              <div className="evidence-head-v2">[{e.citation_no}] {e.knowledge_title}</div>
              <pre className="evidence-content">{e.content_head}</pre>
            </div>
          ))}
        </>
      )
    }
    if (!r) return <Typography.Text type="secondary">未执行</Typography.Text>
    return (
      <>
        <Space><Tag>{r.plan?.effective_mode}</Tag><Tag>{r.status}</Tag>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            文档 {r.elapsed_ms?.doc_ms}ms + 正文 {r.elapsed_ms?.content_ms}ms
          </Typography.Text></Space>
        <Table rowKey={(x) => x.rank + x.title} size="small" style={{ marginTop: 8 }} pagination={false}
               dataSource={r.plan?.candidates || []} locale={{ emptyText: '无候选文档' }}
               columns={[
                 { title: '#', dataIndex: 'rank', width: 36 },
                 { title: '文档', dataIndex: 'title' },
                 ...(view === 'tech' ? [
                   { title: '通道排名', width: 130, render: (_, c) => Object.entries(c.channel_ranks || {}).map(([k, v]) => `${k[0]}:${v}`).join(' ') || '未启用' },
                 ] : []),
                 { title: '得分', dataIndex: 'score', width: 80, render: (v) => (v ?? 0).toFixed(4) },
                 { title: '命中原因', render: (_, c) => (c.reasons || []).join('；') || '—' },
               ]} />
        <Typography.Text strong style={{ display: 'block', margin: '10px 0 6px' }}>正文证据</Typography.Text>
        {(r.evidences || []).map((ev) => (
          <div key={ev.chunk_id} className="evidence-v2">
            <div className="evidence-head-v2">[{ev.citation_no}] {ev.knowledge_title} · {(ev.score ?? 0).toFixed(3)}</div>
            <pre className="evidence-content">{ev.content.slice(0, 260)}</pre>
          </div>
        ))}
        {view === 'tech' && (
          <Alert type="info" style={{ marginTop: 10, fontSize: 12 }}
                 description={<span>越权丢弃 {r.diagnostics?.scope_violation_dropped} · 通道 {JSON.stringify(r.diagnostics?.channels_used)} · 跳过 {JSON.stringify(r.diagnostics?.channel_skipped)} · 降级 {r.diagnostics?.degraded_reason || '无'} · WeKnora BM25/RRF 分项: NOT_OBSERVABLE</span>} />
        )}
      </>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 48px)', overflow: 'auto', padding: 16 }}>
      <Space style={{ marginBottom: 10 }} wrap>
        <Input style={{ width: 420 }} value={query} onChange={(e) => setQuery(e.target.value)}
               placeholder="输入自然语言问题…" onPressEnter={runSingle} />
        <Select value={mode} onChange={setMode} style={{ width: 170 }} options={[
          'native', 'tag_scoped', 'profile_scoped', 'profile_augmented'].map((m) => ({ value: m, label: m }))} />
        <Select value={view} onChange={setView} style={{ width: 140 }}
                options={[{ value: 'business', label: '业务验证模式' }, { value: 'tech', label: '技术调试模式' }]} />
        <Button onClick={runSingle} loading={running}>🔍 执行</Button>
        <Button type="primary" onClick={compareA} loading={running}>A: Native vs Profile</Button>
        <Button onClick={compareB} loading={running}>B: 发布 vs 草稿</Button>
        <Button onClick={() => {
          if (!fromRun) { toast.info('C 对比需要历史快照：请先在 Chat 打开一条回答 → 执行过程 → 「在检索实验室打开」，即可自动带入历史执行'); return }
          compareC()
        }} loading={running}>C: 历史 vs 当前</Button>
        {fromRun && <Tag color="blue">已载入历史快照 {fromRun.id.slice(0, 8)}…</Tag>}
      </Space>
      {compare ? (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 14 }}>
          <div className="lab-col">
            <Typography.Text strong>{compare.left.label}</Typography.Text>
            <ResultBlock label={compare.left.label} r={results[compare.left.key]} snapshot={compare.left.snapshot} />
          </div>
          <div className="lab-col">
            <Typography.Text strong>{compare.right.label}</Typography.Text>
            <ResultBlock label={compare.right.label} r={results[compare.right.key]} />
          </div>
        </div>
      ) : (
        Object.keys(results).length ? (
          <div className="lab-col">
            {Object.entries(results).map(([label, r]) => (
              <div key={label} style={{ marginBottom: 20 }}>
                <Typography.Text strong>{label}</Typography.Text>
                <ResultBlock label={label} r={r} />
              </div>
            ))}
          </div>
        ) : (
          <Typography.Text type="secondary">
            {fromRun ? '已载入历史快照，可执行 C 对比' : '输入问题开始验证；或从 Chat 执行过程页进入以自动带入历史快照。'}
          </Typography.Text>
        )
      )}
      {!ctx?.rag_available && <Alert type="warning" message="WeKnora 检索未配置（rag_available=false）" style={{ marginTop: 12 }} />}
    </div>
  )
}
