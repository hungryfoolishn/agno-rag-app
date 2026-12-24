import React, { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Input, Select, Tag, Tooltip, Typography } from 'antd'
import { Send, Square, Copy, FileText, FileSearch, ThumbsUp, ThumbsDown, PanelRight } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { studio, chat as chatApi } from '../../services/studio.js'
import { chatStream } from '../../services/client.js'
import { useInspectorStore } from '../../stores/inspector.js'


/** Playground 中栏：测试参数 + 对话 + 输入（会话在全局左栏，Trace 在右栏 Inspector） */
export default function ChatWorkspace({ ctx, onToggleInspector, inspectorCollapsed }) {
  const { sessionId } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const inspector = useInspectorStore()
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [events, setEvents] = useState([])
  const [error, setError] = useState(null)
  const [ragEnabled, setRagEnabled] = useState(true)
  const [mode, setMode] = useState('native')
  const abortRef = useRef(null)
  const bottomRef = useRef(null)
  const messagesRef = useRef([])
  const readingHistory = useRef(false)
  const scrollBox = useRef(null)

  const { data: messages = [] } = useQuery({
    queryKey: ['messages', sessionId],
    queryFn: async () => {
      const rows = await chatApi.messages(sessionId)
      return rows.map((m) => ({
        ...m,
        citations: typeof m.citations === 'string'
          ? (() => { try { return JSON.parse(m.citations) } catch { return null } })() : m.citations,
      }))
    },
    enabled: !!sessionId,
  })
  messagesRef.current = messages

  // 该会话的 Run 列表（消息 → run 关联）
  const { data: sessionRuns = [] } = useQuery({
    queryKey: ['runs', sessionId], queryFn: () => studio.runs(sessionId, 100),
    enabled: !!sessionId,
  })

  useEffect(() => { if (ctx?.retrieval?.default_mode) setMode(ctx.retrieval.default_mode) }, [ctx?.retrieval?.default_mode])
  useEffect(() => {
    // 仅当用户已在底部时自动滚动
    if (!readingHistory.current) bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, streaming])

  function newChat() { nav('/chat'); inspector.setPinned(null) }

  function selectRunForMessage(msg) {
    const run = sessionRuns.find((r) => r.assistant_message_id === msg.id)
      || sessionRuns.find((r) => r.original_query === msg.content)
    if (run) {
      inspector.setPinned(null)
      inspector.setActiveRun(run.id)
      if (inspector.collapsed) inspector.toggleCollapsed()
    } else {
      // 旧数据：退化为 trace_url 解析
      if (msg.trace_url) inspector.setActiveRun('__legacy__')
    }
  }

  function openEvidence(msg) {
    selectRunForMessage(msg)
    inspector.setTab('evidence')
    if (inspector.collapsed) inspector.toggleCollapsed()
  }

  async function send() {
    const text = input.trim()
    if (!text || streaming) return
    setInput('')
    setError(null)
    setStreaming(true)
    setEvents([])
    inspector.setPinned(null)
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
      qc.setQueryData(['messages', curSid], (old = []) => {
        const arr = [...(old || [])]
        const idx = arr.findIndex((m) => m.id === localId)
        if (idx >= 0) arr[idx] = { ...arr[idx], content: acc, citations, trace_url: traceUrl, pending: !extra.done, ...extra }
        return arr
      })
    }

    try {
      await chatStream({
        sessionId: sid, message: text, ragEnabled,
        signal: controller.signal,
        onEvent: (ev) => {
          // Inspector 实时事件（真实 SSE，非模拟）
          if (['run_started', 'run_failed', 'run_cancelled'].includes(ev.type) ||
              ev.type.endsWith('_started') || ev.type.endsWith('_completed')) {
            inspector.applyEvent(ev)
          }
          if (ev.type === 'session') {
            curSid = ev.session_id
            if (!sessionId) {
              qc.setQueryData(['messages', curSid], (old = []) => old.length ? old : qc.getQueryData(['messages', 'pending']) || [])
              nav(`/chat/${curSid}`, { replace: true })
            }
          } else if (ev.type === 'token') { acc += ev.content; flushAssistant() }
          else if (ev.type === 'retrieval_started' || ev.type === 'retrieval_completed' || ev.type === 'run_started') {
            evs.push(ev); setEvents([...evs])
          } else if (ev.type === 'citations') citations = ev.citations
          else if (ev.type === 'trace_url') traceUrl = ev.url
          else if (ev.type === 'run_completed') {
            runId = ev.run_id; assistantMsgId = ev.assistant_message_id
            studio.run(runId).then((snap) => {
              inspector.applySnapshot(snap)
              flushAssistant({ done: true, runId, assistantMsgId, metrics: {
                ttft: snap.first_token_ms, llm: snap.model_call_count,
                tool: snap.tool_call_count,
                total: (snap.elapsed_ms?.doc_ms || 0) + (snap.elapsed_ms?.content_ms || 0),
              } })
            }).catch(() => flushAssistant({ done: true, runId, assistantMsgId }))
          } else if (ev.type === 'rag_warning') optimistic.ragWarning = ev.message
          else if (ev.type === 'error') setError(ev.message)
          else if (ev.type === 'done') {
            flushAssistant({ done: true, runId, assistantMsgId })
          }
        },
      })
      qc.invalidateQueries({ queryKey: ['sessions'] })
      if (curSid) qc.invalidateQueries({ queryKey: ['messages', curSid] })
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

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', minWidth: 480 }}>
      {/* 紧凑测试工具栏 */}
      <div className="chat-toolbar-v2">
        <Tag style={{ fontSize: 11 }}><ModelTag /></Tag>
        <Tooltip title={ragEnabled ? '知识库检索：开' : '知识库检索：关'}>
          <button className={'rag-toggle-v2' + (ragEnabled ? ' on' : '')} onClick={() => setRagEnabled(!ragEnabled)}>
            RAG {ragEnabled ? 'ON' : 'OFF'}
          </button>
        </Tooltip>
        <Select size="small" style={{ width: 150 }} value={mode} onChange={setMode}
                options={[
                  { value: 'native', label: '原生检索' },
                  { value: 'tag_scoped', label: '标签限定' },
                  { value: 'profile_scoped', label: '文档级限定' },
                  { value: 'profile_augmented', label: '文档级增强' },
                ]} />
        <span className="muted tiny">知识库 {(ctx?.scope?.kb_ids || []).length} 个</span>
        <Button size="small" icon={<PanelRight size={13} />} style={{ marginLeft: 'auto' }}
                onClick={() => { inspector.toggleCollapsed() }}>
          {inspectorCollapsed ? '展开 Inspector' : '收起 Inspector'}
        </Button>
      </div>

      <div className="chat-scroll" style={{ flex: 1, overflowY: 'auto', padding: '16px 20px' }}
           onScroll={(e) => {
             const el = e.target
             readingHistory.current = el.scrollTop + el.clientHeight < el.scrollHeight - 120
           }}>
        {!sessionId && <ChatIntro ctx={ctx} onPick={(q) => setInput(q)} />}
        {(sessionId ? messages : []).map((m, i) => (
          <MessageItem key={m.id || i} msg={m} sessionId={sessionId}
                       onSelect={() => !m.pending && m.role === 'assistant' && selectRunForMessage(m)}
                       onEvidence={() => openEvidence(m)}
                       streaming={streaming && m.pending} events={m.pending ? events : []} />
        ))}
        <div ref={bottomRef} />
      </div>

      {error && <div className="chat-error">❌ {error}</div>}

      <div className="composer-v2">
        <Input.TextArea value={input} onChange={(e) => setInput(e.target.value)}
                        placeholder={streaming ? '生成中…' : '输入问题，Enter 发送，Shift+Enter 换行'}
                        autoSize={{ minRows: 1, maxRows: 5 }}
                        onPressEnter={(e) => { if (!e.shiftKey) { e.preventDefault(); send() } }}
                        disabled={streaming} />
        {streaming
          ? <Button danger icon={<Square size={14} />} onClick={stop}>停止</Button>
          : <Button type="primary" icon={<Send size={14} />} onClick={send} disabled={!input.trim()}>发送</Button>}
      </div>
    </div>
  )
}

function ModelTag() {
  const { data: ctx } = useQuery({ queryKey: ['studio-context'], queryFn: async () =>
    (await fetch('/api/studio/context')).json() })
  return <span>{ctx?.model || '-'}</span>
}

function ChatIntro({ ctx, onPick }) {
  const demos = ['昆仑数据库的慢查询阈值是多少', '朱雀的吞吐量', 'SL-GW4000 的固件版本是什么']
  return (
    <div className="chat-intro">
      <h2>Agent Playground</h2>
      <p>输入问题，右侧 Inspector 实时展示每次模型调用、工具调用与检索过程。</p>
      <div className="intro-meta">
        <span>知识范围：{ctx?.scope?.config_name || '默认'}</span>
        <span>模式：{ctx?.retrieval?.default_mode || '-'}</span>
      </div>
      <div className="intro-demos">
        <div className="muted" style={{ margin: '8px 0' }}>演示问题（模拟数据）：</div>
        {demos.map((q) => <Button key={q} size="small" onClick={() => onPick(q)} style={{ margin: '0 8px 8px 0' }}>{q}</Button>)}
      </div>
    </div>
  )
}

function MessageItem({ msg, sessionId, onSelect, onEvidence, streaming, events }) {
  const [copied, setCopied] = useState(false)
  const isUser = msg.role === 'user'
  if (isUser) return <div className="msg-row user"><div className="msg-bubble user">{msg.content}</div></div>
  return (
    <div className="msg-row assistant">
      <div className="msg-bubble assistant" onClick={onSelect} style={{ cursor: 'pointer' }}>
        {msg.ragWarning && <div className="rag-warning">⚠️ {msg.ragWarning}</div>}
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content || (msg.pending ? '…' : '')}</ReactMarkdown>
        {!msg.pending && msg.metrics && (
          <div className="msg-metrics tiny">
            {(msg.metrics.total / 1000).toFixed(1)}s · {msg.metrics.llm} Model Calls · {msg.metrics.tool} Tool
            {msg.metrics.ttft ? ` · TTFT ${(msg.metrics.ttft / 1000).toFixed(1)}s` : ''}
          </div>
        )}
        {!msg.pending && (
          <div className="msg-actions" onClick={(e) => e.stopPropagation()}>
            <Tooltip title="复制回答"><Copy size={14} onClick={() => { navigator.clipboard.writeText(msg.content || ''); setCopied(true); setTimeout(() => setCopied(false), 1200) }} /></Tooltip>
            <Tooltip title="查看依据"><FileText size={14} onClick={onEvidence} /></Tooltip>
            <Tooltip title="检索过程（右栏）"><FileSearch size={14} onClick={onSelect} /></Tooltip>
            <Tooltip title="反馈正确"><ThumbsUp size={14} onClick={onEvidence} /></Tooltip>
            <Tooltip title="反馈错误 / 创建问题"><ThumbsDown size={14} onClick={onEvidence} /></Tooltip>
          </div>
        )}
        {msg.citations?.length > 0 && (
          <div className="citations-v2">
            <div className="citations-title">📎 引用来源（编号与正文一致）</div>
            {msg.citations.map((c) => (
              <span key={c.index} className="citation-v2" onClick={onEvidence}>
                <span className="c-idx">[{c.index}]</span>
                <span className="c-src">{c.source}</span>
                <span className="c-score">{Math.round((c.score || 0) * 100)}%</span>
              </span>
            ))}
          </div>
        )}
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
      </div>
    </div>
  )
}

