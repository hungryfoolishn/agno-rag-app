import React, { useEffect, useState } from 'react'
import { di } from '../services/di.js'
import { Field, Loading, Modal, Table, useToast } from '../components/ui.jsx'

export default function Categories() {
  const toast = useToast()
  const [rows, setRows] = useState(null)
  const [editing, setEditing] = useState(null) // null | {id?} | 'new'
  const [form, setForm] = useState({ name: '', parent_id: '', sort_order: 0, description: '', enabled: true })

  async function load() { setRows(await di.categories()) }
  useEffect(() => { load().catch((e) => toast(e.message, 'error')) }, [])

  function openNew() { setForm({ name: '', parent_id: '', sort_order: 0, description: '', enabled: true }); setEditing('new') }
  function openEdit(c) { setForm({ ...c, parent_id: c.parent_id || '' }); setEditing(c.id) }

  async function save() {
    try {
      const data = { ...form, parent_id: form.parent_id || null }
      if (editing === 'new') await di.createCategory(data)
      else await di.updateCategory(editing, data)
      toast('已保存', 'success'); setEditing(null); load()
    } catch (e) { toast(e.message, 'error') }
  }

  async function remove(c) {
    try { await di.deleteCategory(c.id); toast('已删除', 'success'); load() }
    catch (e) { toast(e.message, 'error') }
  }

  if (rows === null) return <Loading />
  return (
    <div className="di-page">
      <div className="di-page-head">
        <h2>业务分类</h2>
        <button className="btn primary" onClick={openNew}>＋ 新建分类</button>
      </div>
      <Table rowKey="id" rows={rows} empty="尚无分类"
        columns={[
          { key: 'path', title: '分类路径', render: (c) => c.path === '/' ? c.name : c.path.replace(/^\/+/, '') },
          { key: 'sort', title: '排序', width: 70, render: (c) => c.sort_order },
          { key: 'enabled', title: '启用', width: 70, render: (c) => c.enabled ? '✅' : '⛔' },
          { key: 'description', title: '说明', render: (c) => c.description || '—' },
          { key: 'op', title: '', width: 150, render: (c) => (
            <span className="actions">
              <button className="btn ghost small" onClick={() => openEdit(c)}>编辑</button>
              <button className="btn ghost small" onClick={() => remove(c)}>删除</button>
            </span>) },
        ]} />
      <Modal open={editing !== null} title={editing === 'new' ? '新建分类' : '编辑分类'} onClose={() => setEditing(null)}>
        <Field label="名称" required><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
        <Field label="父分类">
          <select value={form.parent_id} onChange={(e) => setForm({ ...form, parent_id: e.target.value })}>
            <option value="">（顶级）</option>
            {rows.filter((r) => r.id !== editing).map((r) => (
              <option key={r.id} value={r.id}>{r.path === '/' ? r.name : r.path.replace(/^\/+/, '')}</option>
            ))}
          </select>
        </Field>
        <Field label="排序"><input type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value) })} /></Field>
        <Field label="说明"><input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
        <div className="actions" style={{ justifyContent: 'flex-end' }}>
          <button className="btn ghost" onClick={() => setEditing(null)}>取消</button>
          <button className="btn primary" onClick={save} disabled={!form.name.trim()}>保存</button>
        </div>
      </Modal>
    </div>
  )
}
