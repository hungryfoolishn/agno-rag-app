import React, { useEffect, useState } from 'react'
import { di } from '../services/di.js'
import { Field, Loading, Modal, Table, useToast } from '../components/ui.jsx'

const TYPES = ['TEXT', 'NUMBER', 'ENUM', 'MULTI_SELECT', 'DATE', 'BOOLEAN', 'ENTITY']

export default function AttributeTemplates() {
  const toast = useToast()
  const [rows, setRows] = useState(null)
  const [newName, setNewName] = useState('')
  const [editing, setEditing] = useState(null) // template id
  const [form, setForm] = useState({})

  async function load() { setRows(await di.attrTemplates()) }
  useEffect(() => { load().catch((e) => toast(e.message, 'error')) }, [])

  async function createTemplate() {
    if (!newName.trim()) return
    try {
      await di.createTemplate({ name: newName.trim(), definitions: [] })
      setNewName(''); toast('模板已创建', 'success'); load()
    } catch (e) { toast(e.message, 'error') }
  }

  async function addDefinition() {
    try {
      await di.addDefinition(editing, form)
      toast('字段已添加（新业务字段即刻生效，无需改代码或重新部署）', 'success')
      setEditing(null); load()
    } catch (e) { toast(e.message, 'error') }
  }

  if (rows === null) return <Loading />
  return (
    <div className="di-page">
      <div className="di-page-head">
        <h2>属性模板</h2>
        <div className="actions">
          <input placeholder="新模板名称…" value={newName} onChange={(e) => setNewName(e.target.value)} />
          <button className="btn primary" onClick={createTemplate}>＋ 创建模板</button>
        </div>
      </div>
      <p className="muted small">预置「设备产品模板」「航空业务模板」可编辑；新增字段无需修改代码或重新部署。</p>
      {rows.map((t) => (
        <div key={t.id} className="di-card" style={{ marginBottom: 16 }}>
          <div className="di-page-head" style={{ marginBottom: 8 }}>
            <h3>{t.name}</h3>
            <button className="btn ghost" onClick={() => { setForm({ code: '', name: '', value_type: 'TEXT', enum_options: [], required: false, searchable: true, filterable: false, sort_order: 0 }); setEditing(t.id) }}>
              ＋ 添加字段
            </button>
          </div>
          <Table rowKey="id" rows={t.definitions} empty="尚无字段定义"
            columns={[
              { key: 'code', title: '编码', width: 160 },
              { key: 'name', title: '名称', width: 140 },
              { key: 'value_type', title: '类型', width: 110 },
              { key: 'enum_options', title: '枚举选项', render: (d) => (d.enum_options || []).join(' / ') || '—' },
              { key: 'required', title: '必填', width: 60, render: (d) => d.required ? '是' : '否' },
              { key: 'filterable', title: '可过滤', width: 70, render: (d) => d.filterable ? '是' : '否' },
            ]} />
        </div>
      ))}
      <Modal open={editing !== null} title="添加属性字段" onClose={() => setEditing(null)}>
        <div className="form-grid">
          <Field label="字段编码" required><input value={form.code || ''} onChange={(e) => setForm({ ...form, code: e.target.value })} placeholder="英文标识，如 product_model" /></Field>
          <Field label="字段名称" required><input value={form.name || ''} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="类型">
            <select value={form.value_type} onChange={(e) => setForm({ ...form, value_type: e.target.value })}>
              {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </Field>
          <Field label="排序"><input type="number" value={form.sort_order} onChange={(e) => setForm({ ...form, sort_order: Number(e.target.value) })} /></Field>
        </div>
        {['ENUM', 'MULTI_SELECT'].includes(form.value_type) && (
          <Field label="枚举选项（逗号分隔）">
            <input onChange={(e) => setForm({ ...form, enum_options: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })} />
          </Field>
        )}
        <label className="rag-toggle"><input type="checkbox" checked={!!form.required} onChange={(e) => setForm({ ...form, required: e.target.checked })} /> 必填</label>
        <label className="rag-toggle"><input type="checkbox" checked={form.filterable !== false} onChange={(e) => setForm({ ...form, filterable: e.target.checked })} /> 可过滤</label>
        <div className="actions" style={{ justifyContent: 'flex-end' }}>
          <button className="btn ghost" onClick={() => setEditing(null)}>取消</button>
          <button className="btn primary" onClick={addDefinition} disabled={!form.code?.trim() || !form.name?.trim()}>添加</button>
        </div>
      </Modal>
    </div>
  )
}
