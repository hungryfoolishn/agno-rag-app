import React, { lazy, Suspense } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { Spin } from 'antd'
import AppShell from '../layouts/AppShell.jsx'
import ChatWorkspace from '../features/chat/ChatWorkspace.jsx'
import ContextPanel from '../features/chat/ContextPanel.jsx'

const Lazy = (fn) => {
  const C = lazy(fn)
  return (
    <Suspense fallback={<Spin style={{ display: 'block', margin: '100px auto' }} />}>
      <C />
    </Suspense>
  )
}

function ChatRoute() {
  return (
    <>
      <ChatWorkspace />
      <ContextPanel />
    </>
  )
}

export default function Router() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        {/* Chat Workspace */}
        <Route path="/chat" element={<ChatRoute />} />
        <Route path="/chat/:sessionId" element={<ChatRoute />} />

        {/* Knowledge Workspace */}
        <Route path="/knowledge" element={Lazy(() => import('../features/knowledge/KnowledgeHome.jsx'))} />
        <Route path="/knowledge/:kbId/documents" element={Lazy(() => import('../features/knowledge/DocumentsPage.jsx'))} />
        <Route path="/knowledge/:kbId/documents/:documentId/edit" element={Lazy(() => import('../features/knowledge/DocumentEditorV2.jsx'))} />
        <Route path="/knowledge/:kbId/dictionary" element={Lazy(() => import('../features/knowledge/DictionaryPage.jsx'))} />
        <Route path="/knowledge/:kbId/releases" element={Lazy(() => import('../features/knowledge/ReleasesPage.jsx'))} />
        <Route path="/knowledge/:kbId/lab" element={Lazy(() => import('../features/developer/RetrievalLabPage.jsx'))} />

        {/* Developer Workspace */}
        <Route path="/developer/retrieval" element={Lazy(() => import('../features/developer/RetrievalLabPage.jsx'))} />
        <Route path="/developer/traces" element={Lazy(() => import('../features/developer/TracesPage.jsx').then((m) => ({ default: m.TracesPage })))} />
        <Route path="/developer/traces/:traceId" element={Lazy(() => import('../features/developer/TracesPage.jsx').then((m) => ({ default: m.TraceDetailPage })))} />

        {/* Issues */}
        <Route path="/issues" element={Lazy(() => import('../features/issues/IssuePages.jsx').then((m) => ({ default: m.IssueListPage })))} />
        <Route path="/issues/:caseId" element={Lazy(() => import('../features/issues/IssuePages.jsx').then((m) => ({ default: m.IssueDetailPage })))} />

        {/* Settings */}
        <Route path="/settings" element={Lazy(() => import('../features/settings/SettingsPage.jsx'))} />

        {/* 旧 /di/* 兼容重定向 */}
        <Route path="/di/assets" element={<Navigate to="/knowledge" replace />} />
        <Route path="/di/documents/:documentId" element={<Navigate to="/knowledge" replace />} />
        <Route path="/di/categories" element={<Navigate to="/knowledge" replace />} />
        <Route path="/di/entities" element={<Navigate to="/knowledge" replace />} />
        <Route path="/di/keywords" element={<Navigate to="/knowledge" replace />} />
        <Route path="/di/attributes" element={<Navigate to="/knowledge" replace />} />
        <Route path="/di/lab" element={<Navigate to="/developer/retrieval" replace />} />

        <Route path="*" element={<Navigate to="/chat" replace />} />
      </Route>
    </Routes>
  )
}
