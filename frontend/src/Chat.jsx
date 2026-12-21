import React, { useCallback, useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { chatStream, deleteSession, fetchConfig, fetchMessages, fetchSessions } from './api.js'
import { Link } from 'react-router-dom'

export default function Chat() {
  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(null)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [ragEnabled, setRagEnabled] = useState(true)
  const [cfg, setCfg] = useState(null)
  const [error, setError] = useState(null)
  const abortRef = useRef(null)
  const bottomRef = useRef(null)

  const refreshSessions = useCallback(async () => {
    try {
      setSessions(await fetchSessions())
    } catch {
      /* 后端未就绪时静默 */
    }
  }, [])

  useEffect(() => {
    fetchConfig().then(setCfg).catch(() => {})
    refreshSessions()
    const t = setInterval(refreshSessions, 15000)
    return () => clearInterval(t)
  }, [refreshSessions])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  async function openSession(id) {
    setSessionId(id)
    setError(null)
    try {
      const msgs = await fetchMessages(id)
      setMessages(
        msgs.map((m) => ({
          role: m.role,
          content: m.content,
          citations: m.citations ? JSON.parse(m.citations) : null,
          traceUrl: m.trace_url,
        })),
      )
    } catch (e) {
      setError('加载历史失败: ' + e.message)
    }
  }

  function newChat() {
    setSessionId(null)
    setMessages([])
    setError(null)
  }

  async function removeSession(id) {
    await deleteSession(id)
    if (id === sessionId) newChat()
    refreshSessions()
  }

  async function send() {
    const text = input.trim()
    if (!text || streaming) return
    setInput('')
    setError(null)
    setStreaming(true)
    const assistantMsg = { role: 'assistant', content: '', citations: null, traceUrl: null, pending: true }
    setMessages((m) => [...m, { role: 'user', content: text }, assistantMsg])

    const controller = new AbortController()
    abortRef.current = controller
    let sid = sessionId
    let citations = null
    let traceUrl = null

    try {
      await chatStream({
        sessionId,
        message: text,
        ragEnabled,
        signal: controller.signal,
        onEvent: (ev) => {
          if (ev.type === 'session') {
            sid = ev.session_id
            if (!sessionId) setSessionId(sid)
          } else if (ev.type === 'token') {
            assistantMsg.content += ev.content
            setMessages((m) => [...m.slice(0, -1), { ...assistantMsg }])
          } else if (ev.type === 'citations') {
            citations = ev.citations
          } else if (ev.type === 'trace_url') {
            traceUrl = ev.url
          } else if (ev.type === 'rag_warning') {
            assistantMsg.ragWarning = ev.message
          } else if (ev.type === 'error') {
            setError(ev.message)
          } else if (ev.type === 'done') {
            assistantMsg.citations = citations
            assistantMsg.traceUrl = traceUrl
            assistantMsg.pending = false
            setMessages((m) => [...m.slice(0, -1), { ...assistantMsg }])
          }
        },
      })
      refreshSessions()
    } catch (e) {
      if (e.name !== 'AbortError') setError('请求失败: ' + e.message)
      assistantMsg.pending = false
      setMessages((m) => [...m.slice(0, -1), { ...assistantMsg }])
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
  }

  function stop() {
    abortRef.current?.abort()
  }

  const ragAvailable = cfg?.rag_available

  return (
    <div className="layout">
      <header className="topbar">
        <div className="brand">🤖 AI 助手</div>
        <div className="sub">agno · Langfuse · WeKnora RAG</div>
        <div className="links">
          <Link to="/di/assets">📚 知识管理</Link>
          {cfg?.links?.langfuse && (
            <a href={cfg.links.langfuse} target="_blank" rel="noreferrer">📊 Langfuse</a>
          )}
          {cfg?.links?.weknora && (
            <a href={cfg.links.weknora} target="_blank" rel="noreferrer">📚 知识库管理</a>
          )}
        </div>
      </header>

      <div className="body">
        <aside className="sidebar">
          <button className="new-chat" onClick={newChat}>＋ 新对话</button>
          <div className="session-list">
            {sessions.map((s) => (
              <div
                key={s.id}
                className={'session-item' + (s.id === sessionId ? ' active' : '')}
                onClick={() => openSession(s.id)}
              >
                <span className="title">{s.title}</span>
                <button
                  className="del"
                  title="删除会话"
                  onClick={(e) => {
                    e.stopPropagation()
                    removeSession(s.id)
                  }}
                >
                  ✕
                </button>
              </div>
            ))}
          </div>
        </aside>

        <main className="chat">
          <div className="chat-toolbar">
            <label className={'rag-toggle' + (!ragAvailable ? ' disabled' : '')}>
              <input
                type="checkbox"
                checked={ragEnabled && ragAvailable}
                disabled={!ragAvailable}
                onChange={(e) => setRagEnabled(e.target.checked)}
              />
              知识库检索 {ragAvailable ? '' : '（未配置）'}
            </label>
            <span className="model">{cfg?.model || '…'}</span>
          </div>

          <div className="messages">
            {messages.length === 0 && (
              <div className="empty">开始新的对话 👋{'\n'}开启「知识库检索」可基于 WeKnora 知识库回答并展示引用来源。</div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`msg ${m.role}`}>
                <div className="bubble">
                  {m.ragWarning && <div className="rag-warning">⚠️ {m.ragWarning}</div>}
                  {m.role === 'assistant' ? (
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content || (m.pending ? '…' : '')}</ReactMarkdown>
                  ) : (
                    m.content
                  )}
                  {m.citations?.length > 0 && (
                    <div className="citations">
                      <div className="citations-title">📎 引用来源</div>
                      {m.citations.map((c) => (
                        <div key={c.index} className="citation">
                          <span className="c-idx">[{c.index}]</span>
                          <span className="c-src">{c.source}</span>
                          <span className="c-score">{(c.score * 100).toFixed(0)}%</span>
                          <div className="c-content">{c.content}</div>
                        </div>
                      ))}
                    </div>
                  )}
                  {m.traceUrl && (
                    <a className="trace-link" href={m.traceUrl} target="_blank" rel="noreferrer">
                      🔍 查看 Langfuse Trace
                    </a>
                  )}
                </div>
              </div>
            ))}
            <div ref={bottomRef} />
          </div>

          {error && <div className="error-bar">❌ {error}</div>}

          <div className="composer">
            <textarea
              value={input}
              placeholder="输入消息，Enter 发送，Shift+Enter 换行"
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  send()
                }
              }}
              rows={2}
            />
            {streaming ? (
              <button className="stop" onClick={stop}>停止</button>
            ) : (
              <button className="send" onClick={send} disabled={!input.trim()}>发送</button>
            )}
          </div>
        </main>
      </div>
    </div>
  )
}
