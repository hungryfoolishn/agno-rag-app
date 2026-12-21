import React from 'react'
import { NavLink, Outlet, Link } from 'react-router-dom'

const NAV = [
  { to: '/', label: '智能问答', icon: '💬', end: true },
  { to: '/di/assets', label: '知识资产', icon: '📚' },
  { to: '/di/categories', label: '业务分类', icon: '🗂️' },
  { to: '/di/entities', label: '业务实体', icon: '🏷️' },
  { to: '/di/keywords', label: '关键词管理', icon: '🔑' },
  { to: '/di/attributes', label: '属性模板', icon: '🧩' },
  { to: '/di/lab', label: '检索验证', icon: '🧪' },
]

export default function Layout() {
  return (
    <div className="di-layout">
      <aside className="di-sidebar">
        <div className="di-logo">📐 Document Intelligence</div>
        <nav>
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end}
                     className={({ isActive }) => 'di-nav-item' + (isActive ? ' active' : '')}>
              <span className="icon">{n.icon}</span>{n.label}
            </NavLink>
          ))}
        </nav>
        <div className="di-sidebar-foot">
          <a href="http://192.168.101.16:8063" target="_blank" rel="noreferrer">WeKnora 管理界面 ↗</a>
          <a href="http://192.168.101.16:8062" target="_blank" rel="noreferrer">Langfuse ↗</a>
        </div>
      </aside>
      <div className="di-main">
        <Outlet />
      </div>
    </div>
  )
}
