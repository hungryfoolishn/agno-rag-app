import React from 'react'
import { HashRouter, Route, Routes } from 'react-router-dom'
import { ToastProvider } from './components/ui.jsx'
import Layout from './components/Layout.jsx'
import Chat from './Chat.jsx'
import KnowledgeAssets from './pages/KnowledgeAssets.jsx'
import DocumentEditor from './pages/DocumentEditor.jsx'
import Categories from './pages/Categories.jsx'
import Entities from './pages/Entities.jsx'
import Keywords from './pages/Keywords.jsx'
import AttributeTemplates from './pages/AttributeTemplates.jsx'
import RetrievalLab from './pages/RetrievalLab.jsx'
import './styles.css'

export default function App() {
  return (
    <ToastProvider>
      <HashRouter>
        <Routes>
          {/* 问答保持全屏体验 */}
          <Route path="/" element={<Chat />} />
          {/* 知识管理工作台 */}
          <Route element={<Layout />}>
            <Route path="/di/assets" element={<KnowledgeAssets />} />
            <Route path="/di/documents/:docId" element={<DocumentEditor />} />
            <Route path="/di/categories" element={<Categories />} />
            <Route path="/di/entities" element={<Entities />} />
            <Route path="/di/keywords" element={<Keywords />} />
            <Route path="/di/attributes" element={<AttributeTemplates />} />
            <Route path="/di/lab" element={<RetrievalLab />} />
          </Route>
        </Routes>
      </HashRouter>
    </ToastProvider>
  )
}
