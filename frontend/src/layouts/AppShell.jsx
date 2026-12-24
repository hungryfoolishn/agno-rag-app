import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import { Divider } from 'antd'
import GlobalSidebar from './GlobalSidebar.jsx'
import ChatWorkspace from '../features/chat/ChatWorkspace.jsx'
import ExecutionInspector from '../features/inspector/ExecutionInspector.jsx'
import { useInspectorStore } from '../stores/inspector.js'
import { useUIStore } from '../stores/ui.js'
import { Lazy } from '../app/lazy.jsx'

/** Playground 三栏：全局侧栏（导航+会话）｜Chat｜Execution Inspector；其他路由常规内容 */
export default function AppShell() {
  const inspector = useInspectorStore()
  const ui = useUIStore()
  const isChat = window.location.hash.startsWith('#/chat')

  return (
    <div style={{ display: 'flex', height: '100vh', background: '#F7F8FA', overflow: 'hidden' }}>
      {/* 左：统一侧栏（导航+会话），可折叠 */}
      <div className={'uni-shell-sidebar' + (ui.siderCollapsed ? ' collapsed' : '')} style={{ width: ui.siderCollapsed ? 0 : 240 }}>
        <GlobalSidebar collapsed={ui.siderCollapsed} />
      </div>
      {ui.siderCollapsed && (
        <button className="uni-sider-reveal" onClick={() => ui.toggleSider()}>›</button>
      )}

      <Routes>
        {/* Chat 三栏布局 */}
        <Route path="/chat" element={<PlaygroundSplit inspector={inspector} ui={ui} />} />
        <Route path="/chat/:sessionId" element={<PlaygroundSplit inspector={inspector} ui={ui} />} />

        {/* 其他工作区：常规内容 */}
        <Route path="*" element={
          <div style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
            {LazyContent()}
          </div>
        } />
      </Routes>
    </div>
  )
}

function PlaygroundSplit({ inspector, ui }) {
  if (inspector.fullscreen) {
    return (
      <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        <div style={{ flex: 1, overflow: 'auto', padding: 16, background: '#F7F8FA' }}>
          <Button size="small" icon={<MinimizeIcon />} onClick={() => inspector.toggleFullscreen()}
                  style={{ marginBottom: 10 }}>退出全屏</Button>
          <FullscreenInspector />
        </div>
      </div>
    )
  }
  if (inspector.collapsed) {
    return (
      <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        <MiddleChat ui={ui} />
        <div className="insp-collapsed" onClick={() => inspector.toggleCollapsed()}>
          <span style={{ writingMode: 'vertical-rl', letterSpacing: 2, color: '#64748B', fontSize: 12 }}>Execution Inspector</span>
        </div>
      </div>
    )
  }
  return (
    <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
      <MiddleChat ui={ui} />
      {/* 拖拽分隔条 */}
      <div className="insp-resizer" onMouseDown={(e) => {
        e.preventDefault()
        const startX = e.clientX
        const startW = inspector.width
        const move = (ev) => inspector.setWidth(startW + (startX - ev.clientX))
        const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up) }
        window.addEventListener('mousemove', move)
        window.addEventListener('mouseup', up)
      }} />
      <ExecutionInspector width={inspector.width} />
    </div>
  )
}

function MiddleChat({ ui }) {
  const ctx = useCtx()
  return (
    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 480, borderRight: '1px solid #E5E7EB' }}>
      <ChatWorkspace ctx={ctx} ui={ui} />
    </div>
  )
}

function useCtx() {
  const [ctx, setCtx] = React.useState(null)
  React.useEffect(() => {
    fetch('/api/studio/context').then((r) => r.json()).then(setCtx).catch(() => {})
  }, [])
  return ctx
}

function FullscreenInspector() {
  // 全屏：左执行树 + 右详情（简化为纵向全宽渲染 + 树）
  const { currentRun } = useInspectorStore()
  return (
    <div style={{ display: 'grid', gridTemplateColumns: '320px 1fr', gap: 12, height: '100%' }}>
      <div style={{ borderRight: '1px solid #E5E7EB', overflow: 'auto', paddingRight: 8 }}>
        <Typography.Text strong style={{ fontSize: 12 }}>执行树</Typography.Text>
        <TraceTreeCompact run={currentRun} />
      </div>
      <div style={{ overflow: 'auto' }}>
        <TraceFullDetail run={currentRun} />
      </div>
    </div>
  )
}

function TraceTreeCompact({ run }) {
  const obs = run?.observations || []
  return (
    <div>
      {obs.map((o) => (
        <div key={o.observation_id} className="trace-row" style={{ paddingLeft: (o.parent_observation_id ? 16 : 0) }}>
          <Tag color={o.type === 'GENERATION' ? 'blue' : o.type === 'TOOL' ? 'green' : 'default'} style={{ fontSize: 10 }}>{o.type}</Tag>
          <span className="tiny">{o.name}</span>
          {o.duration_ms != null && <span className="muted tiny"> {o.duration_ms}ms</span>}
        </div>
      ))}
    </div>
  )
}

function TraceFullDetail({ run }) {
  return (
    <div>
      {(run?.observations || []).map((o) => (
        <div key={o.observation_id} className="issue-section">
          <Typography.Text strong>{o.name}</Typography.Text>
          <JsonView data={{ input: o.input, output: o.output, usage: o.usage }} />
        </div>
      ))}
    </div>
  )
}

import { Button, Typography } from 'antd'
import { Minimize2 as MinimizeIcon } from 'lucide-react'
import { JsonView } from '../features/inspector/renderers.jsx'

function LazyContent() {
  return (
    <>
      <Routes>
        <Route path="/knowledge" element={Lazy(() => import('../features/knowledge/KnowledgeHome.jsx'))} />
        <Route path="/knowledge/:kbId/documents" element={Lazy(() => import('../features/knowledge/DocumentsPage.jsx'))} />
        <Route path="/knowledge/:kbId/documents/:documentId/edit" element={Lazy(() => import('../features/knowledge/DocumentEditorV2.jsx'))} />
        <Route path="/knowledge/:kbId/dictionary" element={Lazy(() => import('../features/knowledge/DictionaryPage.jsx'))} />
        <Route path="/knowledge/:kbId/releases" element={Lazy(() => import('../features/knowledge/ReleasesPage.jsx'))} />
        <Route path="/knowledge/:kbId/lab" element={Lazy(() => import('../features/developer/RetrievalLabPage.jsx'))} />
        <Route path="/developer/retrieval" element={Lazy(() => import('../features/developer/RetrievalLabPage.jsx'))} />
        <Route path="/developer/traces" element={Lazy(() => import('../features/developer/TracesPage.jsx').then((m) => ({ default: m.TracesPage })))} />
        <Route path="/developer/traces/:traceId" element={Lazy(() => import('../features/developer/TracesPage.jsx').then((m) => ({ default: m.TraceDetailPage })))} />
        <Route path="/issues" element={Lazy(() => import('../features/issues/IssuePages.jsx').then((m) => ({ default: m.IssueListPage })))} />
        <Route path="/issues/:caseId" element={Lazy(() => import('../features/issues/IssuePages.jsx').then((m) => ({ default: m.IssueDetailPage })))} />
        <Route path="/settings" element={Lazy(() => import('../features/settings/SettingsPage.jsx'))} />
        <Route path="/di/assets" element={<Navigate to="/knowledge" replace />} />
        <Route path="*" element={<Navigate to="/chat" replace />} />
      </Routes>
    </>
  )
}
