import React, { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Empty, Input, Popconfirm, Space, Tooltip, Typography, Spin } from 'antd'
import { Plus, Send, Square, Copy, FileSearch, FileText, Activity, ThumbsUp, ThumbsDown, Pencil, Trash2, MoreHorizontal } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { chat as chatApi } from '../../services/studio.js'
import { chatStream } from '../../services/client.js'
import { studio } from '../../services/studio.js'
import TraceView from '../developer/TraceView.jsx'
import { useUIStore } from '../../stores/ui.js'

export default function ChatWorkspace() {
  const { sessionId } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const openContextPanel = useUIStore((s) => s.openContextPanel)
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [events, setEvents] = useState([])   // 当前回答的执行事件（真实 SSE）
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const abortRef = useRef(null)
  const bottomRef = useRef(null)
  const messagesRef = useRef([])

  const { data: sessions = [] } = useQuery({
    queryKey: ['sessions'], queryFn: chatApi.sessions, refetchInterval: 20000,
  })
  const { data: messages = [], isLoading } = useQuery({
    queryKey: ['messages', sessionId], queryFn: async () => {
      const rows = await chatApi.messages(sessionId)
      return rows.map((m) => ({
        ...m,
        citations: typeof m.citations === 'string'
          ? (() => { try { return JSON.parse(m.citations) } catch { return null } })()
          : m.citations,
      }))
    },
    enabled: !!sessionId,
  })
  const { data: ctx } = useQuery({ queryKey: ['studio-context'], queryFn: studio.context, staleTime: 60000 })

  messagesRef.current = messages

  useEffect(() => {
    if (!sessionId) return
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, streaming])

  function newChat() { nav('/chat'); setEvents([]) }

  async function send() {
    const text = input.trim()
    if (!text || streaming) return
    setInput('')
    setError(null)
    setStreaming(true)
    setEvents([])
    const sid = sessionId || ''
    const localId = `local-${Date.now()}`
    const optimistic = { id: localId, role: 'assistant', content: '', pending: true, citations: null, trace_url: null }
    const userMsg = { id: `u-${localId}`, role: 'user', content: text }
    const targetSid = sid || 'pending'
    qc.setQueryData(['messages', targetSid], (old = []) => [...(old || []), userMsg, optimistic])

    const controller = new AbortController()
    abortRef.current = controller
    let acc = ''
    let citations = null
    let traceUrl = null
    let runId = null
    let assistantMsgId = null
    let curSid = sid
    const evs = []

    const flushAssistant = (extra = {}) => {
      qc.setQueryData(['messages', curSid], (old) => {
        const arr = [...(old || [])]
        const idx = arr.findIndex((m) => m.id === localId)
        if (idx >= 0) arr[idx] = { ...arr[idx], content: acc, citations, trace_url: traceUrl, pending: !extra.done, ...extra }
        return arr
      })
    }

    try {
      await chatStream({
        sessionId: sid,
        message: text,
        ragEnabled: true,
        signal: controller.signal,
        onEvent: (ev) => {
          if (ev.type === 'session') {
            curSid = ev.session_id
            if (!sessionId) {
              // 把乐观数据迁移到正式会话 key 下
              qc.setQueryData(['messages', curSid], (old = []) => old.length ? old : qc.getQueryData(['messages', 'pending']) || [])
              nav(`/chat/${curSid}`, { replace: true })
            }
          }
          else if (ev.type === 'token') { acc += ev.content; flushAssistant() }
          else if (ev.type === 'retrieval_started' || ev.type === 'retrieval_completed' || ev.type === 'run_started') {
            evs.push(ev); setEvents([...evs])
          } else if (ev.type === 'citations') citations = ev.citations
          else if (ev.type === 'trace_url') traceUrl = ev.url
          else if (ev.type === 'run_completed') { runId = ev.run_id; assistantMsgId = ev.assistant_message_id }
          else if (ev.type === 'rag_warning') optimistic.ragWarning = ev.message
          else if (ev.type === 'error') setError(ev.message)
          else if (ev.type === 'done') {
            citations = citations || null
            flushAssistant({ done: true, runId, assistantMsgId: assistantMsgId || undefined })
          }
        },
      })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      if (curSid && curSid !== sessionId) qc.invalidateQueries({ queryKey: ['messages', curSid] })
    } catch (e) {
      if (e.name !== 'AbortError') setError('请求失败: ' + e.message)
      flushAssistant({ done: true })
    } finally {
      setStreaming(false)
      abortRef.current = null
      if (curSid) qc.invalidateQueries({ queryKey: ['messages', curSid] })
    }
  }

  function stop() { abortRef.current?.abort() }

  async function removeSession(sid) {
    await chatApi.deleteSession(sid)
    qc.invalidateQueries({ queryKey: ['sessions'] })
    if (sid === sessionId) newChat()
  }

  const filtered = sessions.filter((s) => !search || (s.title || '').includes(search))
  const grouped = groupByTime(filtered)

  return (
    <div style={{ display: 'flex', height: 'calc(100vh - 48px)' }}>
      {/* 会话列表 */}
      <div style={{ width: 264, borderRight: '1px solid #E5E7EB', background: '#fff', display: 'flex', flexDirection: 'column' }}>
        <div style={{ padding: 12 }}>
          <Button type="primary" icon={<Plus size={15} />} block onClick={newChat}>新建会话</Button>
          <Input.Search placeholder="搜索会话…" size="small" style={{ marginTop: 10 }}
                        value={search} onChange={(e) => setSearch(e.target.value)} allowClear />
        </div>
        <div style={{ flex: 1, overflowY: 'auto', padding: '0 8px 12px' }}>
          {Object.entries(grouped).map(([label, items]) => (
            <div key={label}>
              <div className="session-group-label">{label}</div>
              {items.map((s) => (
                <div key={s.id}
                     className={'session-item-v2' + (s.id === sessionId ? ' active' : '')}
                     onClick={() => nav(`/chat/${s.id}`)}>
                  <span className="session-title">{s.title}</span>
                  <span className="session-ops" onClick={(e) => e.stopPropagation()}>
                    <Tooltip title="重命名">
                      <Pencil size={13} onClick={async () => {
                        const t = window.prompt('新标题', s.title)
                        if (t && t.trim()) { await chatApi.renameSession(s.id, t.trim()); qc.invalidateQueries({ queryKey: ['sessions'] }) }
                      }} />
                    </Tooltip>
                    <Popconfirm title="删除会话？" onConfirm={() => removeSession(s.id)}>
                      <Trash2 size={13} />
                    </Popconfirm>
                  </span>
                </div>
              ))}
            </div>
          ))}
          {!filtered.length && <Empty description="暂无会话" image={Empty.PRESENTED_IMAGE_SIMPLE} />}
        </div>
      </div>

      {/* 对话主区 */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
        <div className="chat-scroll" style={{ flex: 1, overflowY: 'auto', padding: '20px 28px' }}>
          {!sessionId && <ChatIntro ctx={ctx} onPick={(q) => setInput(q)} />}
          {(sessionId ? messages : []).map((m, i) => (
            <MessageItem key={m.id || i} msg={m} sessionId={sessionId}
                         onOpenContext={(tab) => openContextPanel(tab, null, null)}
                         streaming={streaming && m.pending} events={m.pending ? events : []} />
          ))}
          <div ref={bottomRef} />
        </div>
        {error && <div className="chat-error">❌ {error}</div>}
        <div className="composer-v2">
          <Input.TextArea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={streaming ? '生成中…' : '输入问题，Enter 发送，Shift+Enter 换行'}
            autoSize={{ minRows: 1, maxRows: 5 }}
            onPressEnter={(e) => { if (!e.shiftKey) { e.preventDefault(); send() } }}
            disabled={streaming}
          />
          {streaming
            ? <Button danger icon={<Square size={14} />} onClick={stop}>停止</Button>
            : <Button type="primary" icon={<Send size={14} />} onClick={send} disabled={!input.trim()}>发送</Button>}
        </div>
      </div>
    </div>
  )
}

function groupByTime(list) {
  const now = Date.now()
  const g = { '今天': [], '7天内': [], '更早': [] }
  for (const s of list) {
    const t = new Date(s.updated_at).getTime()
    if (now - t < 86400000) g['今天'].push(s)
    else if (now - t < 7 * 86400000) g['7天内'].push(s)
    else g['更早'].push(s)
  }
  return Object.fromEntries(Object.entries(g).filter(([, v]) => v.length))
}

function ChatIntro({ ctx, onPick }) {
  const demos = ['昆仑数据库的慢查询阈值是多少', '朱雀的吞吐量', 'SL-GW4000 的固件版本是什么']
  return (
    <div className="chat-intro">
      <h2>智能问答</h2>
      <p>基于知识库检索的 AI 助手。回答附带引用编号 [n]，可点击查看原始依据。</p>
      <div className="intro-meta">
        <span>知识范围：{ctx?.scope?.config_name || '默认'}</span>
        <span>检索模式：{ctx?.retrieval?.default_mode || '-'}</span>
        <span>模型：{ctx?.retrieval ? '' : ''}{ctx?.links?.langfuse ? 'Trace 已启用' : 'Trace 未启用'}</span>
      </div>
      <div className="intro-demos">
        <div className="muted" style={{ margin: '8px 0' }}>演示问题（模拟数据）：</div>
        {demos.map((q) => <Button key={q} size="small" onClick={() => onPick(q)} style={{ margin: '0 8px 8px 0' }}>{q}</Button>)}
      </div>
    </div>
  )
}

export function MessageItem({ msg, sessionId, onOpenContext, streaming, events }) {
  const [copied, setCopied] = useState(false)
  const [traceOpen, setTraceOpen] = useState(false)
  const isUser = msg.role === 'user'
  const runCtxReady = !!(msg.assistantMsgId && sessionId)

  function openTab(tab) {
    // 依据/检索/执行 面板：从服务端读取该消息的 run 快照
    onOpenContext(tab, { sessionId, messageId: msg.assistantMsgId || msg.id, fallbackTrace: msg.trace_url })
  }

  if (isUser) {
    return <div className="msg-row user"><div className="msg-bubble user">{msg.content}</div></div>
  }
  return (
    <div className="msg-row assistant">
      <div className="msg-bubble assistant">
        {msg.ragWarning && <div className="rag-warning">⚠️ {msg.ragWarning}</div>}
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content || (msg.pending ? '…' : '')}</ReactMarkdown>
        {streaming && events.length > 0 && (
          <div className="exec-live">
            {events.map((e, i) => (
              <div key={i} className="exec-live-line">
                {e.type === 'run_started' && '▸ 开始执行'}
                {e.type === 'retrieval_started' && `▸ 检索中：${e.query}`}
                {e.type === 'retrieval_completed' && `▸ 检索完成（${e.mode}，候选 ${e.candidates}，证据 ${e.evidences}）`}
              </div>
            ))}
          </div>
        )}
        {!msg.pending && (
          <div className="msg-actions">
            <Tooltip title="复制回答"><Copy size={14} onClick={() => { navigator.clipboard.writeText(msg.content || ''); setCopied(true); setTimeout(() => setCopied(false), 1500) }} /></Tooltip>
            {copied && <span className="muted tiny">已复制</span>}
            <Tooltip title="查看依据"><FileText size={14} onClick={() => openTab('evidence')} /></Tooltip>
            <Tooltip title="检索过程"><FileSearch size={14} onClick={() => openTab('retrieval')} /></Tooltip>
            <Tooltip title="执行过程"><Activity size={14} onClick={() => openTab('execution')} /></Tooltip>
            <Tooltip title="反馈正确"><ThumbsUp size={14} onClick={() => openTab('feedback')} /></Tooltip>
            <Tooltip title="反馈错误 / 创建问题"><ThumbsDown size={14} onClick={() => openTab('feedback')} /></Tooltip>
            {msg.trace_url && <a href={msg.trace_url} target="_blank" rel="noreferrer" className="trace-a"><Activity size={14} /></a>}
          </div>
        )}
        {msg.citations?.length > 0 && (
          <div className="citations-v2">
            <div className="citations-title">📎 引用来源（编号与正文一致）</div>
            {msg.citations.map((c) => (
              <div key={c.index} className="citation-v2" onClick={() => openTab('evidence')}>
                <span className="c-idx">[{c.index}]</span>
                <span className="c-src">{c.source}</span>
                <span className="c-score">{Math.round((c.score || 0) * 100)}%</span>
              </div>
            ))}
          </div>
        )}
        {msg.trace_url && !msg.pending && (
          <div className="trace-inline-wrap">
            <button className="trace-inline-toggle" onClick={() => setTraceOpen(!traceOpen)}>
              🔍 {traceOpen ? '收起执行 Trace' : '展开执行 Trace'}（站内查看，无需跳转）
            </button>
            {traceOpen && <TraceView traceId={msg.trace_url.split('/').pop()} compact />}
          </div>
        )}
      </div>
    </div>
  )
}
