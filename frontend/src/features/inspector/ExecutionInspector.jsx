import React, { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button, Collapse, Empty, Input, Space, Spin, Tag, Tooltip, Typography } from 'antd'
import { Maximize2, Minimize2, Pin, PinOff, RefreshCw, Copy, Search } from 'lucide-react'
import { studio } from '../../services/studio.js'
import { useInspectorStore } from '../../stores/inspector.js'
import { MessagesRenderer, ToolDefsRenderer, JsonView, LongText, ChunkRenderer } from './renderers.jsx'

const TYPE_COLOR = { GENERATION: 'blue', TOOL: 'green', RETRIEVAL: 'orange', EMBEDDING: 'purple', AGENT_RUN: 'default', ERROR: 'red' }

/** 常驻 Execution Inspector（右栏） */
export default function ExecutionInspector({ width, onResize, collapsed, fullscreen, onToggleFullscreen }) {
  const { currentRun, pinnedRunId, setPinned, tab, setTab } = useInspectorStore()
  const [nodeSearch, setNodeSearch] = useState('')

  if (collapsed) {
    return (
      <div className="insp-collapsed" onClick={() => useInspectorStore.getState().toggleCollapsed()}>
        <Typography.Text style={{ writingMode: 'vertical-rl', letterSpacing: 2, color: '#64748B', fontSize: 12 }}>
          Execution Inspector
        </Typography.Text>
      </div>
    )
  }

  const run = currentRun
  // 历史 Run 数据自动加载（liveOnly 骨架 → API 拉取真实快照）
  React.useEffect(() => {
    if (run && run.liveOnly && run.runId && (!run.observations || run.observations.length === 0)) {
      studio.run(run.runId).then((snap) => {
        useInspectorStore.getState().applySnapshot(snap)
      }).catch(() => {})
    }
  }, [run?.runId, run?.liveOnly])
  const stats = run ? {
    total: run.elapsed_ms ? (run.elapsed_ms.doc_ms || 0) + (run.elapsed_ms.content_ms || 0) : null,
    ttft: run.first_token_ms,
    llm: run.model_call_count ?? (run.observations || []).filter((o) => o.type === 'GENERATION').length,
    tool: run.tool_call_count ?? (run.observations || []).filter((o) => o.type === 'TOOL').length,
    tokens: (run.observations || []).reduce((a, o) => a + (o.usage?.total || 0), 0) || null,
  } : null

  return (
    <div className="inspector" style={{ width }}>
      <div className="insp-header">
        <Space size={6}>
          <Typography.Text strong style={{ fontSize: 13 }}>Execution Inspector</Typography.Text>
          {run?.status && <Tag color={run.status === 'RUNNING' ? 'processing' : run.status === 'COMPLETED' ? 'success' : 'error'} style={{ fontSize: 10 }}>{run.status}</Tag>}
        </Space>
        <Space size={2}>
          <Tooltip title={pinnedRunId ? '已固定（点击恢复跟随最新）' : '跟随最新 Run'}>
            <Button size="small" type={pinnedRunId ? 'primary' : 'text'}
                    icon={pinnedRunId ? <Pin size={12} /> : <PinOff size={12} />}
                    onClick={() => setPinned(pinnedRunId ? null : run?.runId)} />
          </Tooltip>
          <Tooltip title="全屏">
            <Button size="small" icon={<Maximize2 size={12} />} onClick={onToggleFullscreen} />
          </Tooltip>
        </Space>
      </div>
      <div className="insp-stats">
        {run ? (
          <>
            <span>Run {run.id?.slice(0, 8)}…</span>
            {stats?.total != null && <span>{(stats.total / 1000).toFixed(1)}s</span>}
            {stats?.ttft != null && <span>TTFT {(stats.ttft / 1000).toFixed(1)}s</span>}
            <span>LLM {stats.llm}</span>
            <span>Tool {stats.tool}</span>
            {stats.tokens && <span>{stats.tokens} tokens</span>}
          </>
        ) : <span className="muted tiny">发送问题后，执行过程将在此显示</span>}
      </div>
      <div className="insp-tabs">
        {['trace', 'retrieval', 'evidence', 'config'].map((t) => (
          <Button key={t} size="small" type={tab === t ? 'primary' : 'text'} onClick={() => setTab(t)}>
            {{ trace: 'Trace', retrieval: '检索', evidence: '证据', config: '配置' }[t]}
          </Button>
        ))}
      </div>
      <div className="insp-body">
        {!run && <Empty description="发送问题后，执行过程将在此显示" image={Empty.PRESENTED_IMAGE_SIMPLE} style={{ marginTop: 60 }} />}
        {run && tab === 'trace' && <TraceTab run={run} nodeSearch={nodeSearch} setNodeSearch={setNodeSearch} />}
        {run && tab === 'retrieval' && <RetrievalTab run={run} />}
        {run && tab === 'evidence' && <EvidenceTab run={run} />}
        {run && tab === 'config' && <ConfigTab run={run} />}
      </div>
    </div>
  )
}

function buildTree(observations) {
  const byParent = {}
  const ids = new Set(observations.map((o) => o.observation_id))
  for (const o of observations) {
    const p = o.parent_observation_id && ids.has(o.parent_observation_id) ? o.parent_observation_id : '__root__'
    ;(byParent[p] = byParent[p] || []).push(o)
  }
  for (const k of Object.keys(byParent)) byParent[k].sort((a, b) => (a.sequence || 0) - (b.sequence || 0))
  return byParent
}

function TraceTab({ run, nodeSearch, setNodeSearch }) {
  const [expanded, setExpanded] = useState({})
  const observations = run.observations || []
  const tree = useMemo(() => buildTree(observations), [observations])
  const roots = tree['__root__'] || []
  const q = nodeSearch.toLowerCase()

  function renderNode(o, depth) {
    const children = tree[o.observation_id] || []
    const matches = !q || (o.name || '').toLowerCase().includes(q) ||
      JSON.stringify(o.input || {}).toLowerCase().includes(q) ||
      JSON.stringify(o.output || {}).toLowerCase().includes(q)
    const childrenHtml = children.map((c) => renderNode(c, depth + 1)).filter(Boolean)
    if (q && !matches && !childrenHtml.some(Boolean)) return null
    const isOpen = expanded[o.observation_id] ?? depth < 2
    return (
      <div key={o.observation_id}>
        <NodeRow o={o} depth={depth} open={isOpen} onToggle={() => setExpanded({ ...expanded, [o.observation_id]: !isOpen })}
                 hasChildren={children.length > 0} />
        {isOpen && <div style={{ paddingLeft: 16 }}>{childrenHtml}<NodeDetail o={o} /></div>}
      </div>
    )
  }

  return (
    <div>
      <Space style={{ marginBottom: 8 }} size={4}>
        <Input size="small" prefix={<Search size={11} />} placeholder="搜索节点与输入输出"
               value={nodeSearch} onChange={(e) => setNodeSearch(e.target.value)} style={{ width: 200 }} allowClear />
        <Button size="small" onClick={() => { const all = {}; for (const o of observations) all[o.observation_id] = true; setExpanded(all) }}>全部展开</Button>
        <Button size="small" onClick={() => setExpanded({})}>全部收起</Button>
      </Space>
      {roots.map((o) => renderNode(o, 0))}
      {!roots.length && <Empty description="暂无观测节点" image={Empty.PRESENTED_IMAGE_SIMPLE} />}
    </div>
  )
}

function NodeRow({ o, depth, open, onToggle, hasChildren }) {
  const color = TYPE_COLOR[o.type] || 'default'
  return (
    <div className="trace-row" onClick={onToggle} style={{ paddingLeft: depth * 14 }}>
      <span className="trace-caret">{hasChildren ? (open ? '▾' : '▸') : '·'}</span>
      <span className="trace-seq tiny">#{o.sequence}</span>
      <Tag color={o.status === 'FAILED' ? 'red' : color} style={{ fontSize: 10 }}>{o.type}</Tag>
      <span className="trace-name">{o.name}</span>
      {o.duration_ms != null && <span className="muted tiny">{o.duration_ms}ms</span>}
      {o.usage?.total && <span className="muted tiny">{o.usage.total} tok</span>}
      {o.status !== 'COMPLETED' && <Tag style={{ fontSize: 10 }} color={o.status === 'RUNNING' ? 'processing' : 'error'}>{o.status}</Tag>}
    </div>
  )
}

function NodeDetail({ o }) {
  const input = o.input || {}
  const output = o.output || {}
  if (o.type === 'GENERATION') {
    return (
      <div className="node-detail">
        <Collapse size="small" defaultActiveKey={['input']} items={[
          { key: 'input', label: 'Input · Messages / Tools / Parameters', children: (
            <Collapse size="small" items={[
              { key: 'm', label: `Messages（${(input.messages || []).length} 条，真实发送内容）`,
                children: <MessagesRenderer messages={input.messages || []} /> },
              { key: 't', label: `Tool Definitions（${(input.tool_definitions || []).length}）`,
                children: <ToolDefsRenderer tools={input.tool_definitions || []} /> },
              { key: 'p', label: 'Parameters',
                children: <JsonView data={input.request_params || {}} /> },
            ]} />
          ) },
          { key: 'output', label: 'Output', children: renderGenerationOutput(output) },
        ]} />
      </div>
    )
  }
  if (o.type === 'TOOL') {
    return (
      <div className="node-detail">
        <Collapse size="small" defaultActiveKey={['model_args']} items={[
          { key: 'model_args', label: '① 模型生成的参数', children: <JsonView data={input.model_arguments || {}} /> },
          { key: 'resolved', label: '② 解析后的实际执行参数', children: <JsonView data={output.resolved_arguments || {}} /> },
          { key: 'request', label: '③ WeKnora / 服务端请求', children: <JsonView data={output.weknora_request || {}} /> },
          { key: 'response', label: '④ 上游返回结果', children:
            output.weknora_response ? <ChunkRenderer chunks={(output.weknora_response.hits || []).map((h) => ({ ...h, content: h.content_head }))} />
            : output.retrieval ? <JsonView data={{ mode: output.retrieval.mode, status: output.retrieval.status, candidates: output.retrieval.candidates?.slice(0, 5) }} />
            : <span className="muted tiny">NOT_CAPTURED</span> },
          { key: 'returned', label: '⑤ 返回给模型的内容', children: <LongText text={output.returned_to_model} limit={500} /> },
          { key: 'raw', label: 'Raw JSON', children: <JsonView data={{ input, output }} /> },
        ]} />
      </div>
    )
  }
  if (o.type === 'RETRIEVAL') {
    return <div className="node-detail"><JsonView data={{ input, output }} /></div>
  }
  return <div className="node-detail"><JsonView data={{ input, output }} /></div>
}

function renderGenerationOutput(output) {
  if (!output || Object.keys(output).length === 0) return <span className="muted tiny">流式回答完成（IO 由 Langfuse Generation 合并补齐）</span>
  if (output.tool_calls?.length) {
    return (
      <div>
        <Typography.Text strong style={{ fontSize: 12 }}>模型请求调用工具：</Typography.Text>
        {output.tool_calls.map((tc, i) => (
          <div key={i} style={{ marginTop: 6 }}>
            <Tag color="green">Requested Tool</Tag>
            <span style={{ fontFamily: 'monospace', fontSize: 13 }}>{tc.name}</span>
            <pre className="evidence-content" style={{ maxHeight: 160 }}>{tc.arguments}</pre>
            <span className="muted tiny">tool_call_id: {tc.id}</span>
          </div>
        ))}
        <LongText label="finish_reason" text={output.finish_reason || 'NOT_CAPTURED'} limit={60} />
        {output.usage && <JsonView data={output.usage} />}
      </div>
    )
  }
  return (
    <div>
      {output.content_length != null && <Tag>{output.content_length} 字符</Tag>}
      <LongText text={output.content_preview} limit={500} marker={output.content_length != null && output.content_length > 500 ? 'SOURCE_TRUNCATED（完整内容见回答正文）' : null} />
      {output.finish_reason && <div className="kv"><span className="k">finish_reason</span><span>{output.finish_reason}</span></div>}
      {output.usage && <div className="kv"><span className="k">usage</span><span>{JSON.stringify(output.usage)}</span></div>}
    </div>
  )
}

function RetrievalTab({ run }) {
  const nav = window.location
  const cands = run.candidates || []
  const diag = run.diagnostics || {}
  const obsRetr = (run.observations || []).filter((o) => o.type === 'TOOL')
  return (
    <div>
      <div className="kv"><span className="k">原始问题</span><span>{run.original_query}</span></div>
      <div className="kv"><span className="k">生效模式</span><Tag>{run.effective_mode || run.retrieval_mode || '-'}</Tag></div>
      <div className="kv"><span className="k">知识范围</span><span>{(run.scope_kb_ids || []).map((k) => k.slice(0, 8) + '…').join(', ') || '全库'}</span></div>
      <div className="kv"><span className="k">耗时</span><span>文档 {run.elapsed_ms?.doc_ms ?? '—'}ms · 正文 {run.elapsed_ms?.content_ms ?? '—'}ms</span></div>
      <div className="kv"><span className="k">越权丢弃</span><span>{diag.scope_violation_dropped ?? 0}</span></div>
      <Typography.Text strong style={{ display: 'block', margin: '10px 0 6px' }}>文档候选（{cands.length}）</Typography.Text>
      {cands.map((c) => (
        <div key={c.rank} className="cand-v2">
          <span className="c-rank">#{c.rank}</span><span className="c-title">{c.title}</span>
          <span className="c-score">{(c.score || 0).toFixed(4)}</span>
          <div className="muted tiny">{(c.reasons || []).join('；') || '—'}</div>
        </div>
      ))}
      <Typography.Text strong style={{ display: 'block', margin: '10px 0 6px' }}>检索调用（{obsRetr.length}）</Typography.Text>
      {obsRetr.map((o) => (
        <div key={o.observation_id} className="cand-v2">
          <b className="tiny">{o.name}</b> <Tag style={{ fontSize: 10 }}>{o.status}</Tag>
          {o.duration_ms != null && <span className="muted tiny">{o.duration_ms}ms</span>}
        </div>
      ))}
      <Button block style={{ marginTop: 10 }}
              onClick={() => nav.href = `/knowledge/dummy/lab`}>
        在检索实验室打开
      </Button>
    </div>
  )
}

function EvidenceTab({ run }) {
  const cited = run.citations || []
  const evs = run.evidences || []
  return (
    <div>
      <Typography.Text strong style={{ display: 'block', marginBottom: 6 }}>实际引用（编号与正文一致）</Typography.Text>
      {cited.length ? cited.map((c) => {
        const ev = evs.find((e) => e.citation_no === c.index) || {}
        return (
          <div key={c.index} className="evidence-v2">
            <div className="evidence-head-v2">
              <span className="c-idx">[{c.index}]</span><b>{c.source || ev.knowledge_title}</b>
              <Tag style={{ fontSize: 10 }}>{Math.round((c.score || 0) * 100)}%</Tag>
              {ev.knowledge_id && <span className="muted tiny">knowledge {ev.knowledge_id.slice(0, 8)}…</span>}
            </div>
            <LongText text={ev.content_head || c.content} limit={280} />
          </div>
        )
      }) : <span className="muted tiny">本次回答无引用</span>}
      <Typography.Text strong style={{ display: 'block', margin: '10px 0 6px' }}>召回但未被引用（{evs.length - cited.length}）</Typography.Text>
      {evs.filter((e) => !cited.some((c) => c.index === e.citation_no)).map((e) => (
        <div key={e.chunk_id} className="evidence-v2 dim">
          <div className="evidence-head-v2">{e.knowledge_title} · {Math.round((e.score || 0) * 100)}%</div>
          <LongText text={e.content_head} limit={200} />
        </div>
      ))}
    </div>
  )
}

function ConfigTab({ run }) {
  return (
    <div>
      <Typography.Text strong style={{ display: 'block', marginBottom: 6 }}>Run Configuration</Typography.Text>
      <div className="kv"><span className="k">Run ID</span><span style={{ fontFamily: 'monospace', fontSize: 12 }}>{run.id}</span></div>
      <div className="kv"><span className="k">会话</span><span style={{ fontFamily: 'monospace', fontSize: 12 }}>{run.session_id}</span></div>
      <div className="kv"><span className="k">Trace</span><span style={{ fontFamily: 'monospace', fontSize: 12 }}>{run.trace_id || '—'}</span></div>
      <div className="kv"><span className="k">Retrieval Mode</span><Tag>{run.effective_mode || run.retrieval_mode || '-'}</Tag></div>
      <div className="kv"><span className="k">知识库</span><span>{(run.scope_kb_ids || []).map((k) => k.slice(0, 8) + '…').join(', ')}</span></div>
      <div className="kv"><span className="k">降级</span><span>{run.fallback_reason || '无'}</span></div>
      {run.trace_url && (
        <Button size="small" href={run.trace_url} target="_blank" style={{ marginTop: 8 }}>
          Langfuse 原生 Trace ↗
        </Button>
      )}
    </div>
  )
}
