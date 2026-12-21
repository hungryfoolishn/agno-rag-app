import React, { useEffect, useState } from 'react'
import { di } from '../services/di.js'
import { Field, Loading, Modal, Table, useToast } from '../components/ui.jsx'

export default function Entities() {
  const toast = useToast()
  const [rows, setRows] = useState(null)
  const [q, setQ] = useState('')
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState({})
  const [aliasInput, setAliasInput] = useState('')

  async function load() { setRows(await di.entities()) }
  useEffect(() => { load().catch((e) => toast(e.message, 'error')) }, [])

  function openNew() {
    setForm({ entity_type: 'product', standard_name: '', standard_code: '', aliases: [], description: '', scope: 'CN', enabled: true })
    setEditing('new')
  }
  function openEdit(e) { setForm({ ...e, aliases: e.aliases.map((a) => a.alias) }); setEditing(e.id) }

  async function save() {
    try {
      let warnings = []
      if (editing === 'new') warnings = (await di.createEntity(form)).warnings || []
      else warnings = (await di.updateEntity(editing, form)).warnings || []
      warnings.forEach((w) => toast(w, 'info'))
      toast('已保存', 'success'); setEditing(null); load()
    } catch (e) { toast(e.message, 'error') }
  }

  const filtered = (rows || []).filter((r) => !q || r.standard_name.toLowerCase().includes(q.toLowerCase()))

  if (rows === null) return <Loading />
  return (
    <div className="di-page">
      <div className="di-page-head">
        <h2>业务实体</h2>
        <button className="btn primary" onClick={openNew}>＋ 新建实体</button>
      </div>
      <div className="di-filters"><input placeholder="搜索实体…" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      <Table rowKey="id" rows={filtered} empty="尚无实体。实体用于查询理解中的产品/对象识别。"
        columns={[
          { key: 'standard_name', title: '标准名称' },
          { key: 'type', title: '类型', width: 90, render: (r) => r.entity_type },
          { key: 'code', title: '编码', width: 120, render: (r) => r.standard_code || '—' },
          { key: 'aliases', title: '别名', render: (r) => (
            <span className="alias-wrap">{r.aliases.filter((a) => a.alias !== r.standard_name).map((a) => (
              <span key={a.id} className="kw-chip">{a.alias}
                <button className="chip-x" onClick={async () => { await di.removeAlias(a.id); load() }}>✕</button>
              </span>))}</span>) },
          { key: 'scope', title: '范围', width: 60 },
          { key: 'enabled', title: '启用', width: 60, render: (r) => r.enabled ? '✅' : '⛔' },
          { key: 'op', title: '', width: 130, render: (r) => (
            <span className="actions"><button className="btn ghost small" onClick={() => openEdit(r)}>编辑</button>
              <button className="btn ghost small" onClick={async () => { await di.deleteEntity(r.id); load() }}>删除</button></span>) },
        ]} />
      <Modal open={editing !== null} title={editing === 'new' ? '新建实体' : '编辑实体'} onClose={() => setEditing(null)} width={600}>
        <div className="form-grid">
          <Field label="标准名称" required><input value={form.standard_name || ''} onChange={(e) => setForm({ ...form, standard_name: e.target.value })} /></Field>
          <Field label="类型"><input value={form.entity_type || ''} onChange={(e) => setForm({ ...form, entity_type: e.target.value })} /></Field>
          <Field label="标准编码"><input value={form.standard_code || ''} onChange={(e) => setForm({ ...form, standard_code: e.target.value })} /></Field>
          <Field label="业务范围">
            <select value={form.scope || 'CN'} onChange={(e) => setForm({ ...form, scope: e.target.value })}>
              <option value="CN">CN</option><option value="EN">EN</option>
            </select>
          </Field>
        </div>
        <Field label="别名（Enter 添加，大小写不敏感，冲突时提示一词多义）">
          <input value={aliasInput} onChange={(e) => setAliasInput(e.target.value)}
                 onKeyDown={(e) => { if (e.key === 'Enter' && aliasInput.trim()) {
                   if (!(form.aliases || []).includes(aliasInput.trim())) setForm({ ...form, aliases: [...(form.aliases || []), aliasInput.trim()] })
                   setAliasInput('')
                 } }} />
        </Field>
        <div className="kw-list">{(form.aliases || []).map((a) => (
          <span key={a} className="kw-chip">{a}
            <button className="chip-x" onClick={() => setForm({ ...form, aliases: form.aliases.filter((x) => x !== a) })}>✕</button></span>))}
        </div>
        <Field label="描述"><input value={form.description || ''} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        <label className="rag-toggle"><input type="checkbox" checked={form.enabled !== false}
          onChange={(e) => setForm({ ...form, enabled: e.target.checked })} /> 启用</label>
        <div className="actions" style={{ justifyContent: 'flex-end' }}>
          <button className="btn ghost" onClick={() => setEditing(null)}>取消</button>
          <button className="btn primary" onClick={save} disabled={!form.standard_name?.trim()}>保存</button>
        </div>
      </Modal>
    </div>
  )
}
