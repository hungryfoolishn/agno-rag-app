// playground-v21-marker
import React, { useMemo, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Empty, Input, Popconfirm, Tag, Tooltip, Typography } from 'antd'
import { MessageSquareText, BookOpen, Bug, Settings, Plus, Search, Trash2, Pencil } from 'lucide-react'
import { chat as chatApi } from '../services/studio.js'

const NAV = [
  { key: '/chat', icon: MessageSquareText, label: '智能问答' },
  { key: '/knowledge', icon: BookOpen, label: '知识中心' },
  { key: '/issues', icon: Bug, label: '问题中心' },
  { key: '/settings', icon: Settings, label: '系统设置' },
]

/** 统一左栏：导航 + 会话列表合并（Playground 三栏布局的左栏） */
export default function GlobalSidebar({ collapsed }) {
  const nav = useNavigate()
  const loc = useLocation()
  const isChat = loc.pathname.startsWith('/chat')
  const qc = useQueryClient()
  const { data: sessions = [] } = useQuery({
    queryKey: ['sessions'], queryFn: chatApi.sessions, refetchInterval: 20000,
  })
  const [search, setSearch] = useState('')

  async function removeSession(sid) {
    await chatApi.deleteSession(sid)
    qc.invalidateQueries({ queryKey: ['sessions'] })
    if (loc.pathname.includes(sid)) nav('/chat')
  }

  const filtered = sessions.filter((s) => !search || (s.title || '').includes(search))
  const groups = { '今天': [], '7天内': [], '更早': [] }
  const now = Date.now()
  for (const s of filtered) {
    const t = new Date(s.updated_at).getTime()
    if (now - t < 86400000) g_today(groups, s)
    else if (now - t < 7 * 86400000) groups['7天内'].push(s)
    else groups['更早'].push(s)
  }
  function g_today(g, s) { g['今天'].push(s) }

  return (
    <div className="uni-sidebar">
      <div className="uni-logo">UR Agent Playground</div>
      <div style={{ padding: '10px 10px 4px' }}>
        <Button type="primary" icon={<Plus size={14} />} block onClick={() => nav('/chat')}>新建对话</Button>
      </div>
      <nav style={{ padding: '4px 8px' }}>
        {NAV.map((n) => (
          <div key={n.key}
               className={'uni-nav-item' + (loc.pathname.startsWith(n.key) ? ' active' : '')}
               onClick={() => nav(n.key)}>
            <n.icon size={15} /><span>{n.label}</span>
          </div>
        ))}
      </nav>
      {isChat && (
        <div className="uni-sessions">
          <div className="uni-sessions-head">
            <Input size="small" placeholder="搜索会话" prefix={<Search size={12} />}
                   value={search} onChange={(e) => setSearch(e.target.value)} allowClear />
          </div>
          <div style={{ flex: 1, overflowY: 'auto', padding: '0 6px' }}>
            {Object.entries(groups).map(([label, items]) => items.length > 0 && (
              <div key={label}>
                <div className="session-group-label">{label}</div>
                {items.map((s) => {
                  const active = loc.pathname.includes(s.id)
                  return (
                    <div key={s.id} className={'session-item-v2' + (active ? ' active' : '')}
                         onClick={() => nav(`/chat/${s.id}`)}>
                      <span className="session-title">{s.title}</span>
                      <span className="session-ops" onClick={(e) => e.stopPropagation()}>
                        <Tooltip title="重命名"><Pencil size={12} onClick={async () => {
                          const t = window.prompt('新标题', s.title)
                          if (t && t.trim()) { await chatApi.renameSession(s.id, t.trim()); qc.invalidateQueries({ queryKey: ['sessions'] }) }
                        }} /></Tooltip>
                        <Popconfirm title="删除会话？" onConfirm={() => removeSession(s.id)}>
                          <Trash2 size={12} />
                        </Popconfirm>
                      </span>
                    </div>
                  )
                })}
              </div>
            ))}
            {!filtered.length && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无会话" />}
          </div>
        </div>
      )}
      <div className="uni-foot">
        <div>服务状态</div>
        <SpaceStatus />
      </div>
    </div>
  )
}

function SpaceStatus() {
  const { data: ctx } = useQuery({ queryKey: ['studio-context'], queryFn: async () =>
    (await fetch('/api/studio/context')).json() })
  return (
    <div style={{ marginTop: 4 }}>
      <Tag color={ctx?.trace_available ? 'success' : 'warning'} style={{ fontSize: 10 }}>
        Trace {ctx?.trace_available ? '可用' : '降级'}
      </Tag>
      <Tag color={ctx?.rag_available ? 'success' : 'error'} style={{ fontSize: 10 }}>
        RAG {ctx?.rag_available ? '可用' : '未配置'}
      </Tag>
    </div>
  )
}
