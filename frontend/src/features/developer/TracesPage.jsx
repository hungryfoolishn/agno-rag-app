import React, { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Alert, Button, Space, Spin, Table, Tag, Typography } from 'antd'
import { studio } from '../../services/studio.js'

export function TracesPage() {
  const nav = useNavigate()
  const { data, isLoading } = useQuery({ queryKey: ['traces'], queryFn: () => studio.traces(30), refetchInterval: 30000 })
  if (isLoading) return <Spin style={{ display: 'block', margin: '80px auto' }} />
  if (data && data.available === false) {
    return <Alert type="warning" showIcon message="追踪服务暂不可用" description={data.reason || 'Langfuse 不可用，检索与知识维护不受影响。'} style={{ margin: 24 }} />
  }
  const traces = data?.data || []
  return (
    <div style={{ padding: 16 }}>
      <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 10 }}>
        近期执行记录（Langfuse 同步，约数秒延迟）。技术详情仅展示真实记录节点。
      </Typography.Text>
      <Table rowKey="id" size="small" pagination={{ pageSize: 20 }}
             dataSource={traces}
             columns={[
               { title: 'Trace ID', dataIndex: 'id', width: 130, render: (v) => <a onClick={() => nav(`/developer/traces/${v}`)}>{v.slice(0, 12)}…</a> },
               { title: '名称', dataIndex: 'name', width: 120 },
               { title: '时间', dataIndex: 'timestamp', width: 170 },
               { title: '会话', dataIndex: 'sessionId', width: 140, render: (v) => v ? v.slice(0, 10) + '…' : '—' },
               { title: '延迟(ms)', width: 100, render: (_, r) => r.latency ?? '—' },
               { title: '操作', width: 130, render: (_, r) => (
                 <Space>
                   <Button size="small" onClick={() => nav(`/developer/traces/${r.id}`)}>详情</Button>
                   <Button size="small" href={`/api/studio/traces/${r.id}`} target="_blank">原始 JSON</Button>
                 </Space>) },
             ]} />
    </div>
  )
}

export function TraceDetailPage() {
  const { traceId } = useParams()
  const nav = useNavigate()
  const { data, isLoading } = useQuery({ queryKey: ['trace', traceId], queryFn: () => studio.trace(traceId, true) })
  if (isLoading) return <Spin style={{ display: 'block', margin: '80px auto' }} />
  if (data?.available === false) return <Alert type="warning" message={data.reason} style={{ margin: 24 }} />
  if (!data?.found) return <Alert type="info" message="Trace 不存在或已过期" style={{ margin: 24 }} />
  const t = data.trace

  function Node({ o, depth = 0 }) {
    const [open, setOpen] = useState(depth < 1)
    const latency = o.latency != null ? `${Number(o.latency).toFixed(2)}s` : ''
    return (
      <div style={{ paddingLeft: depth * 18 }}>
        <div className="trace-node">
          <span className="trace-caret" onClick={() => setOpen(!open)}>{(o.children || []).length ? (open ? '▾' : '▸') : '·'}</span>
          <Tag color={o.type === 'GENERATION' ? 'blue' : o.type === 'TOOL' ? 'green' : 'default'} style={{ fontSize: 11 }}>{o.type}</Tag>
          <b style={{ fontSize: 13 }}>{o.name}</b>
          {latency && <span className="muted tiny"> {latency}</span>}
          {o.usage?.total && <span className="muted tiny"> tokens {o.usage.total}</span>}
        </div>
        {open && (
          <div style={{ paddingLeft: 20 }}>
            {o.input != null && <div className="trace-io"><span className="muted tiny">输入</span><pre className="evidence-content">{JSON.stringify(o.input, null, 1)?.slice(0, 600)}</pre></div>}
            {o.output != null && <div className="trace-io"><span className="muted tiny">输出</span><pre className="evidence-content">{JSON.stringify(o.output, null, 1)?.slice(0, 600)}</pre></div>}
            {(o.children || []).map((c) => <Node key={c.id} o={c} depth={depth + 1} />)}
          </div>
        )}
      </div>
    )
  }

  return (
    <div style={{ padding: 16 }}>
      <Space style={{ marginBottom: 12 }}>
        <Button onClick={() => nav('/developer/traces')}>← 返回列表</Button>
        <Typography.Text code>{t.id}</Typography.Text>
        <Button href={`/api/studio/traces/${t.id}`} target="_blank">原始 JSON</Button>
        <Button href={`/api/studio/traces/${t.id}?deep=true`} target="_blank">深度 JSON（含 IO）</Button>
      </Space>
      <div className="kv"><span className="k">名称</span><span>{t.name}</span></div>
      <div className="kv"><span className="k">会话</span><span>{t.sessionId || '—'}</span></div>
      <div className="kv"><span className="k">时间</span><span>{t.timestamp}</span></div>
      <div className="kv"><span className="k">延迟</span><span>{t.latency ?? '—'}s</span></div>
      <Typography.Text strong style={{ display: 'block', margin: '12px 0 6px' }}>执行树（真实记录节点）</Typography.Text>
      {(t.observation_tree || []).length
        ? t.observation_tree.map((o) => <Node key={o.id} o={o} />)
        : <Typography.Text type="secondary">暂无观测节点</Typography.Text>}
    </div>
  )
}
