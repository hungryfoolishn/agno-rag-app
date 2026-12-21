import React, { createContext, useCallback, useContext, useState } from 'react'

// ---------- Toast ----------
const ToastCtx = createContext(null)

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const push = useCallback((msg, type = 'info') => {
    const id = Date.now() + Math.random()
    setToasts((t) => [...t, { id, msg, type }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3500)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toast-wrap">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.type}`}>{t.msg}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

export const useToast = () => useContext(ToastCtx)

// ---------- 状态标签 ----------
const STATUS_COLORS = {
  DRAFT: '#b45309', PUBLISHED: '#047857', REVIEW_REQUIRED: '#92400e',
  DISABLED: '#6b7280', ARCHIVED: '#6b7280',
  SOURCE_CHANGED: '#b91c1c', DELETED: '#7f1d1d', OK: '#047857',
  enabled: '#047857', disabled: '#6b7280',
  completed: '#047857', pending: '#b45309', processing: '#2563eb', failed: '#b91c1c',
  PENDING: '#b45309', BUILDING: '#2563eb', READY: '#047857', STALE: '#b45309', FAILED: '#b91c1c',
  NOT_CREATED: '#6b7280',
}

export function StatusTag({ status, prefix }) {
  const color = STATUS_COLORS[status] || '#475569'
  return (
    <span className="status-tag" style={{ background: color + '18', color, border: `1px solid ${color}44` }}>
      {prefix ? prefix + ' ' : ''}{status || '-'}
    </span>
  )
}

// ---------- 空状态 / 加载 ----------
export function Empty({ text, children }) {
  return (
    <div className="empty-state">
      <div>{text || '暂无数据'}</div>
      {children}
    </div>
  )
}

export function Loading() {
  return <div className="loading">加载中…</div>
}

// ---------- 简易表格 ----------
export function Table({ columns, rows, rowKey, empty }) {
  if (!rows || rows.length === 0) return <Empty text={empty} />
  return (
    <table className="di-table">
      <thead>
        <tr>{columns.map((c) => <th key={c.key} style={c.width ? { width: c.width } : null}>{c.title}</th>)}</tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={rowKey ? (typeof rowKey === 'function' ? rowKey(r, i) : r[rowKey] ?? i) : i}>
            {columns.map((c) => <td key={c.key}>{c.render ? c.render(r, i) : r[c.key]}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// ---------- 弹窗 ----------
export function Modal({ open, title, onClose, children, width }) {
  if (!open) return null
  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal" style={{ width: width || 560 }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <span>{title}</span>
          <button className="modal-close" onClick={onClose}>✕</button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  )
}

export const Field = ({ label, children, required }) => (
  <label className="field">
    <span className="field-label">{label}{required && <em>*</em>}</span>
    {children}
  </label>
)
