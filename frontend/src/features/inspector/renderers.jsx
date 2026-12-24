import React, { useState } from 'react'
import { Button, Collapse, Table, Tag, Typography } from 'antd'
import { ChevronDown, ChevronRight, Copy } from 'lucide-react'

/** 长文本渲染：默认折叠摘要，一键展开全文 + 复制（无静默截断） */
export function LongText({ text, limit = 400, label, marker }) {
  const [open, setOpen] = useState(false)
  if (text == null) return <span className="muted tiny">{marker || 'NOT_CAPTURED'}</span>
  const str = String(text)
  const long = str.length > limit
  return (
    <div className="longtext">
      {label && <span className="muted tiny">{label} </span>}
      {marker && <Tag style={{ fontSize: 10 }}>{marker}</Tag>}
      <pre className={open ? 'longtext-full' : 'longtext-clip'}>{open ? str : str.slice(0, limit) + (long ? ` …（共 ${str.length} 字符）` : '')}</pre>
      {long && (
        <Button size="small" onClick={() => setOpen(!open)}>
          {open ? '收起' : `展开全文（剩余 ${str.length - limit} 字符）`}
        </Button>
      )}
      <Button size="small" icon={<Copy size={11} />} onClick={() => navigator.clipboard.writeText(str)}>复制</Button>
    </div>
  )
}

/** JSON 渲染：格式化 + 折叠 + 复制（无双重转义） */
export function JsonView({ data, maxDepth = 3 }) {
  const [raw, setRaw] = useState(false)
  let pretty = ''
  try { pretty = JSON.stringify(data, null, 2) } catch { pretty = String(data) }
  return (
    <div className="json-view">
      <Button size="small" style={{ marginBottom: 4 }} onClick={() => setRaw(!raw)}>{raw ? 'Pretty' : 'Raw'}</Button>
      <Button size="small" icon={<Copy size={11} />} style={{ marginBottom: 4, marginLeft: 6 }}
              onClick={() => navigator.clipboard.writeText(pretty)}>复制</Button>
      <pre className="evidence-content" style={{ maxHeight: 420 }}>{raw ? String(data) : pretty}</pre>
    </div>
  )
}

const ROLE_COLOR = { system: 'default', user: 'blue', assistant: 'green', tool: 'orange', developer: 'purple' }

/** 模型输入 Messages 渲染：按真实顺序逐条展示（role/长度/工具引用/展开） */
export function MessagesRenderer({ messages = [] }) {
  const [open, setOpen] = useState({})
  if (!messages.length) return <span className="muted tiny">NOT_CAPTURED</span>
  return (
    <div className="msg-renderer">
      {messages.map((m, i) => {
        const role = m.role || 'unknown'
        const content = typeof m.content === 'string' ? m.content : JSON.stringify(m.content)
        const isOpen = open[i] ?? (role === 'user' && i >= messages.length - 2)
        const hasToolCalls = m.tool_calls?.length > 0
        return (
          <div key={i} className="msg-item">
            <div className="msg-item-head" onClick={() => setOpen({ ...open, [i]: !isOpen })}>
              {isOpen ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
              <Tag color={ROLE_COLOR[role] || 'default'} style={{ fontSize: 11 }}>{role.toUpperCase()}</Tag>
              <span className="muted tiny">{content?.length ?? 0} 字符</span>
              {m.tool_call_id && <Tag style={{ fontSize: 10 }}>tool_call_id: {m.tool_call_id.slice(0, 10)}…</Tag>}
              {hasToolCalls && <Tag color="green" style={{ fontSize: 10 }}>{m.tool_calls.length} tool call</Tag>}
              <Copy size={11} style={{ marginLeft: 'auto', cursor: 'pointer' }}
                    onClick={(e) => { e.stopPropagation(); navigator.clipboard.writeText(content || '') }} />
            </div>
            {isOpen && (
              <pre className="evidence-content">{content || (hasToolCalls ? JSON.stringify(m.tool_calls, null, 1) : '(空)')}</pre>
            )}
            {hasToolCalls && isOpen && m.tool_calls.map((tc, j) => (
              <div key={j} className="msg-item" style={{ marginLeft: 12 }}>
                <Tag color="green" style={{ fontSize: 10 }}>tool_call</Tag>
                <span className="tiny" style={{ fontFamily: 'monospace' }}>{tc.function?.name}</span>
                <pre className="evidence-content" style={{ maxHeight: 160 }}>{tc.function?.arguments}</pre>
              </div>
            ))}
          </div>
        )
      })}
    </div>
  )
}

/** 工具定义渲染（模型实际可用工具） */
export function ToolDefsRenderer({ tools = [] }) {
  if (!tools.length) return <span className="muted tiny">NOT_CAPTURED</span>
  return (
    <Collapse size="small" items={tools.map((t, i) => {
      const f = t.function || t
      const params = f.parameters?.properties || {}
      return {
        key: i,
        label: <span><Tag color="green" style={{ fontSize: 10 }}>tool</Tag> {f.name}</span>,
        children: (
          <div>
            <p style={{ fontSize: 12.5 }}>{f.description || '（无描述）'}</p>
            <Table rowKey={k => String(k)} size="small" pagination={false}
                   dataSource={Object.entries(params).map(([k, v]) => ({ key: k, name: k, ...v }))}
                   columns={[
                     { title: '参数', dataIndex: 'name', width: 130 },
                     { title: '类型', width: 100, render: (_, r) => r.type || '—' },
                     { title: '说明', dataIndex: 'description' },
                     { title: '必填', width: 60, render: (_, r) =>
                       (f.parameters?.required || []).includes(r.name) ? <Tag color="error">必填</Tag> : '可选' },
                   ]} />
            <LongText label="原始 Schema" text={JSON.stringify(t, null, 2)} limit={120} />
          </div>
        ),
      }
    })} />
  )
}

/** WeKnora Chunk 渲染（可折叠原文，Score ≠ 业务正确率） */
export function ChunkRenderer({ chunks = [] }) {
  const [open, setOpen] = useState({})
  if (!chunks.length) return <span className="muted tiny">无数据</span>
  return (
    <div>
      {chunks.map((c, i) => (
        <div key={c.chunk_id || i} className="chunk-render">
          <div className="chunk-head">
            <span className="c-idx">[{i + 1}]</span>
            <b>{c.title || c.knowledge_title || '未知文档'}</b>
            {c.score != null && <Tag style={{ fontSize: 10 }}>score {Number(c.score).toFixed(3)}（排序参考）</Tag>}
            {c.chunk_id && <span className="muted tiny">chunk {String(c.chunk_id).slice(0, 8)}…</span>}
            <button className="trace-io-btn" onClick={() => setOpen({ ...open, [i]: !open[i] })}>
              {open[i] ? '收起原文' : '展开原文'}
            </button>
            <Copy size={11} style={{ cursor: 'pointer' }}
                  onClick={() => navigator.clipboard.writeText(c.content || '')} />
          </div>
          {open[i] && <pre className="evidence-content">{c.content || c.content_head || '（无内容）'}</pre>}
        </div>
      ))}
    </div>
  )
}
