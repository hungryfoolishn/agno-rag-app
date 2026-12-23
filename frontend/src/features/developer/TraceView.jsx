import React, { useState } from 'react'
import { Button, Spin, Tag } from 'antd'
import { studio } from '../../services/studio.js'

/** 执行树节点（真实记录节点，可展开看 IO 摘要） */
export function TraceNode({ o, depth = 0 }) {
  const [open, setOpen] = useState(depth < 1)
  const [showIO, setShowIO] = useState(false)
  const latency = o.latency != null ? `${Number(o.latency).toFixed(2)}s` : ''
  const hasIO = o.input != null || o.output != null
  return (
    <div style={{ paddingLeft: depth * 16 }}>
      <div className="trace-node">
        <span className="trace-caret" onClick={() => setOpen(!open)}>
          {(o.children || []).length ? (open ? '▾' : '▸') : '·'}
        </span>
        <Tag color={o.type === 'GENERATION' ? 'blue' : o.type === 'TOOL' ? 'green' : 'default'} style={{ fontSize: 11 }}>
          {o.type}
        </Tag>
        <b style={{ fontSize: 13 }}>{o.name}</b>
        {latency && <span className="muted tiny"> {latency}</span>}
        {o.usage?.total && <span className="muted tiny"> tokens {o.usage.total}</span>}
        {hasIO && (
          <button className="trace-io-btn" onClick={(e) => { e.stopPropagation(); setShowIO(!showIO) }}>
            {showIO ? '收起 IO' : '查看 IO'}
          </button>
        )}
      </div>
      {open && (
        <div style={{ paddingLeft: 18 }}>
          {showIO && (
            <>
              {o.input != null && <div className="trace-io"><span className="muted tiny">输入</span><pre className="evidence-content">{JSON.stringify(o.input, null, 1)?.slice(0, 600)}</pre></div>}
              {o.output != null && <div className="trace-io"><span className="muted tiny">输出</span><pre className="evidence-content">{JSON.stringify(o.output, null, 1)?.slice(0, 600)}</pre></div>}
            </>
          )}
          {(o.children || []).map((c) => <TraceNode key={c.id} o={c} depth={depth + 1} />)}
        </div>
      )}
    </div>
  )
}

/** Trace 执行树视图（站内渲染，无需跳转 Langfuse） */
export default function TraceView({ traceId, compact = false }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState(null)

  React.useEffect(() => {
    if (!traceId) return
    setLoading(true)
    studio.trace(traceId, false)
      .then((d) => {
        if (d.available === false) setErr(d.reason || '追踪服务暂不可用')
        else if (!d.found) setErr('Trace 不存在或尚未同步（Langfuse 有数秒延迟，可稍后重试）')
        else setData(d.trace)
      })
      .catch((e) => setErr(e.message))
      .finally(() => setLoading(false))
  }, [traceId])

  if (!traceId) return <span className="muted tiny">本次回答未生成 Trace</span>
  if (loading) return <Spin size="small" style={{ display: 'block', margin: '10px auto' }} />
  if (err) {
    return (
      <div className="trace-inline-error">
        <span className="muted tiny">⚠️ {err}</span>
        <Button size="small" onClick={() => { setErr(null); setData(null); setLoading(true); studio.trace(traceId).then((d) => { if (d.found) setData(d.trace); else setErr(d.reason || '未同步'); setLoading(false) }).catch((e2) => setErr(e2.message)).finally(() => setLoading(false)) }} style={{ marginLeft: 8 }}>重试</Button>
      </div>
    )
  }
  if (!data) return null
  return (
    <div className="trace-inline">
      {!compact && (
        <div className="kv" style={{ marginBottom: 6 }}>
          <span className="k">Trace ID</span><span className="tiny" style={{ fontFamily: 'monospace' }}>{data.id}</span>
          <span className="k" style={{ marginLeft: 12 }}>延迟</span><span>{data.latency ?? '—'}s</span>
        </div>
      )}
      {(data.observation_tree || []).length
        ? data.observation_tree.map((o) => <TraceNode key={o.id} o={o} />)
        : <span className="muted tiny">暂无观测节点</span>}
      <div style={{ marginTop: 8 }}>
        <Button size="small" href={`/api/studio/traces/${traceId}`} target="_blank">原始 JSON</Button>
        <Button size="small" href={`/developer/traces/${traceId}`} target="_blank" style={{ marginLeft: 6 }}>在调试中心打开</Button>
      </div>
    </div>
  )
}
