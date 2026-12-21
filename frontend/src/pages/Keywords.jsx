import React, { useEffect, useState } from 'react'
import { di } from '../services/di.js'
import { Field, Loading, Modal, Table, useToast } from '../components/ui.jsx'

export default function Keywords() {
  const toast = useToast()
  const [rows, setRows] = useState(null)
  const [q, setQ] = useState('')
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState({})
  const [aliasInput, setAliasInput] = useState('')

  async function load() { setRows(await di.keywords()) }
  useEffect(() => { load().catch((e) => toast(e.message, 'error')) }, [])

  function openNew() {
    setForm({ standard_text: '', aliases: [], is_core: false, weight: 0.5, enabled: true, review_status: 'CONFIRMED', document_ids: [] })
    setEditing('new')
  }
  function openEdit(k) { setForm({ ...k }); setEditing(k.id) }

  async function save() {
    try {
      if (editing === 'new') await di.createKeyword(form)
      else await di.updateKeyword(editing, form)
      toast('已保存', 'success'); setEditing(null); load()
    } catch (e) { toast(e.message, 'error') }
  }

  const filtered = (rows || []).filter((r) => !q || r.standard_text.toLowerCase().includes(q.toLowerCase())
    || (r.aliases || []).some((a) => a.toLowerCase().includes(q.toLowerCase())))

  if (rows === null) return <Loading />
  return (
    <div className="di-page">
      <div className="di-page-head">
        <h2>业务关键词</h2>
        <button className="btn primary" onClick={openNew}>＋ 新建关键词</button>
      </div>
      <p className="muted small">
        完整业务概念保护：检索时「非自愿退票」与「退票」是不同概念，长概念优先匹配，不会被字符串包含关系折叠。
      </p>
      <div className="di-filters"><input placeholder="搜索关键词或别名…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <Table rowKey="id" rows={filtered} empty="尚无业务关键词"
        columns={[
          { key: 'standard_text', title: '标准词', render: (r) => (
            <span>{r.is_core && <span title="核心词" style={{ color: '#d97706' }}>★ </span>}{r.standard_text}</span>) },
          { key: 'aliases', title: '别名', render: (r) => (r.aliases || []).join(' / ') || '—' },
          { key: 'weight', title: '权重', width: 70, render: (r) => r.weight.toFixed(2) },
          { key: 'docs', title: '关联文档', width: 90, render: (r) => r.document_ids.length },
          { key: 'source', title: '来源', width: 80 },
          { key: 'review', title: '审核', width: 110, render: (r) => <span className={r.review_status === 'PENDING' ? 'warn-text' : ''}>{r.review_status}</span> },
          { key: 'enabled', title: '启用', width: 60, render: (r) => r.enabled ? '✅' : '⛔' },
          { key: 'op', title: '', width: 130, render: (r) => (
            <span className="actions"><button className="btn ghost small" onClick={() => openEdit(r)}>编辑</button>
              <button className="btn ghost small" onClick={async () => { await di.deleteKeyword(r.id); load() }}>删除</button></span>) },
        ]} />
      <Modal open={editing !== null} title={editing === 'new' ? '新建关键词' : '编辑关键词'} onClose={() => setEditing(null)} width={600}>
        <Field label="标准词（完整业务概念）" required>
          <input value={form.standard_text || ''} onChange={(e) => setForm({ ...form, standard_text: e.target.value })} placeholder="如：退票手续费" />
        </Field>
        <Field label="别名（Enter 添加）">
          <input value={aliasInput} onChange={(e) => setAliasInput(e.target.value)}
                 onKeyDown={(e) => { if (e.key === 'Enter' && aliasInput.trim()) {
                   setForm({ ...form, aliases: [...(form.aliases || []), aliasInput.trim()] }); setAliasInput('')
                 } }} />
        </Field>
        <div className="kw-list">{(form.aliases || []).map((a) => (
          <span key={a} className="kw-chip">{a}
            <button className="chip-x" onClick={() => setForm({ ...form, aliases: form.aliases.filter((x) => x !== a) })}>✕</button></span>))}
        </div>
        <div className="form-grid">
          <Field label="权重 (0-1)"><input type="number" step="0.1" min="0" max="1" value={form.weight ?? 0.5}
            onChange={(e) => setForm({ ...form, weight: Number(e.target.value) })} /></Field>
          <Field label="审核状态">
            <select value={form.review_status || 'CONFIRMED'} onChange={(e) => setForm({ ...form, review_status: e.target.value })}>
              <option value="CONFIRMED">CONFIRMED（已确认）</option>
              <option value="PENDING">PENDING（待审核）</option>
            </select>
          </Field>
        </div>
        <label className="rag-toggle">
          <input type="checkbox" checked={!!form.is_core} onChange={(e) => setForm({ ...form, is_core: e.target.checked })} /> 核心词 ★
        </label>
        <label className="rag-toggle">
          <input type="checkbox" checked={form.enabled !== false} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} /> 启用
        </label>
        <div className="actions" style={{ justifyContent: 'flex-end' }}>
          <button className="btn ghost" onClick={() => setEditing(null)}>取消</button>
          <button className="btn primary" onClick={save} disabled={!form.standard_text?.trim()}>保存</button>
        </div>
      </Modal>
    </div>
  )
}
