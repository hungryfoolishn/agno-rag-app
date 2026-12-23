import React, { useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Input, Modal, Select, Space, Spin, Table, Tag, Typography, Form, message } from 'antd'
import { di } from '../../services/di.js'
import { KbSubNav } from './DocumentsPage.jsx'

const MENU = [
  { key: 'entities', label: '实体与别名' },
  { key: 'keywords', label: '业务关键词' },
  { key: 'categories', label: '业务分类' },
  { key: 'templates', label: '属性模板' },
]

export default function DictionaryPage() {
  const [params] = useSearchParams()
  const [active, setActive] = useState(params.get('tab') || 'entities')
  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 48px)' }}>
      <KbSubNav active="dictionary" />
      <div style={{ padding: '10px 16px', borderBottom: '1px solid #E5E7EB' }}>
        <Space>
          {MENU.map((m) => (
            <Button key={m.key} type={active === m.key ? 'primary' : 'text'} size="small"
                    onClick={() => setActive(m.key)}>{m.label}</Button>
          ))}
        </Space>
      </div>
      <div style={{ flex: 1, overflow: 'auto', padding: 16 }}>
        {active === 'entities' && <Entities />}
        {active === 'keywords' && <Keywords />}
        {active === 'categories' && <Categories />}
        {active === 'templates' && <Templates />}
      </div>
    </div>
  )
}

function Entities() {
  const qc = useQueryClient()
  const toast = message
  const nav = useNavigate()
  const [rows, setRows] = useState(null)
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()
  const [aliases, setAliases] = useState([])
  const [aliasV, setAliasV] = useState('')

  async function load() { setRows(await di.entities()) }
  useEffect(() => { load() }, [])

  async function save() {
    const v = await form.validateFields()
    try {
      const r = (await di.createEntity({ ...v, aliases }))(0)
      ;(r.warnings || []).forEach((w) => toast.warning(w))
      toast.success('已保存')
      setOpen(false); load(); qc.invalidateQueries({ queryKey: ['di-entities'] })
    } catch (e) { toast.error(e.message) }
  }

  const cols = [
    { title: '标准名称', dataIndex: 'standard_name' },
    { title: '类型', dataIndex: 'entity_type', width: 90 },
    { title: '别名', render: (_, r) => {
      const list = r.aliases.filter((a) => a.alias !== r.standard_name)
      return list.length ? list.map((a) => (
        <Tag key={a.id} closable onClose={async () => { await di.removeAlias(a.id); load() }}>{a.alias}</Tag>
      )) : <span className="muted">无</span>
    } },
    { title: '编码', dataIndex: 'standard_code', width: 120, render: (v) => v || '—' },
    { title: '操作', width: 100, render: (_, r) => (
      <Space>
        <Button size="small" onClick={() => { form.setFieldsValue(r); setAliases(r.aliases.map((a) => a.alias)); setOpen(r.id) }}>编辑</Button>
        <Button size="small" danger onClick={async () => { await di.deleteEntity(r.id); load() }}>删除</Button>
      </Space>) },
  ]

  if (rows === null) return <Spin />
  return (
    <>
      <Button type="primary" size="small" onClick={() => { form.resetFields(); setAliases([]); setOpen('new') }}>＋ 新建实体</Button>
      <Table rowKey="id" size="small" style={{ marginTop: 12 }} columns={cols} dataSource={rows} pagination={{ pageSize: 15 }} />
      <Modal open={!!open} title="实体" onCancel={() => setOpen(false)} onOk={save}>
        <Form form={form} layout="vertical">
          <Form.Item name="standard_name" label="标准名称" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="entity_type" label="类型" initialValue="product"><Input /></Form.Item>
          <Form.Item name="standard_code" label="标准编码"><Input /></Form.Item>
          <Form.Item name="description" label="描述"><Input /></Form.Item>
        </Form>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>别名（Enter 添加；同名别名跨实体将提示一词多义）</Typography.Text>
        <Space.Compact style={{ width: '100%', marginTop: 6 }}>
          <Input value={aliasV} onChange={(e) => setAliasV(e.target.value)}
                 onPressEnter={() => { if (aliasV.trim() && !aliases.includes(aliasV.trim())) { setAliases([...aliases, aliasV.trim()]); setAliasV('') } }} />
          <Button onClick={() => { if (aliasV.trim()) { setAliases([...aliases, aliasV.trim()]); setAliasV('') } }}>添加</Button>
        </Space.Compact>
        <div style={{ marginTop: 8 }}>{aliases.map((a) => <Tag key={a} closable onClose={() => setAliases(aliases.filter((x) => x !== a))}>{a}</Tag>)}</div>
      </Modal>
    </>
  )
}

function Keywords() {
  const toast = message
  const [rows, setRows] = useState(null)
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [form] = Form.useForm()
  const [aliases, setAliases] = useState([])
  const [aliasV, setAliasV] = useState('')

  async function load() { setRows(await di.keywords()) }
  useEffect(() => { load() }, [])

  async function save() {
    const v = await form.validateFields()
    await di.createKeyword({ ...v, aliases, document_ids: [] })
    toast.success('已保存'); setOpen(false); load()
  }

  const filtered = (rows || []).filter((r) => !q || r.standard_text.includes(q) || (r.aliases || []).some((a) => a.includes(q)))
  const cols = [
    { title: '标准词', dataIndex: 'standard_text', render: (t, r) => (r.is_core ? '★ ' : '') + t },
    { title: '别名', render: (_, r) => (r.aliases || []).join(' / ') || '—' },
    { title: '权重', dataIndex: 'weight', width: 70 },
    { title: '关联文档', width: 90, render: (_, r) => r.document_ids.length },
    { title: '状态', dataIndex: 'enabled', width: 70, render: (v) => v ? '✅' : '⛔' },
    { title: '', width: 80, render: (_, r) => <Button size="small" danger onClick={async () => { await di.deleteKeyword(r.id); load() }}>删除</Button> },
  ]
  if (rows === null) return <Spin />
  return (
    <>
      <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 8 }}>
        完整概念保护：检索时「非自愿退票」≠「退票」，最长概念优先匹配。
      </Typography.Text>
      <Space style={{ marginBottom: 10 }}>
        <Button type="primary" size="small" onClick={() => { form.resetFields(); setAliases([]); setOpen(true) }}>＋ 新建关键词</Button>
        <Input.Search placeholder="搜索…" style={{ width: 220 }} value={q} onChange={(e) => setQ(e.target.value)} allowClear />
      </Space>
      <Table rowKey="id" size="small" columns={cols} dataSource={filtered} pagination={{ pageSize: 15 }} />
      <Modal open={open} title="业务关键词" onCancel={() => setOpen(false)} onOk={save}>
        <Form form={form} layout="vertical">
          <Form.Item name="standard_text" label="标准词（完整业务概念）" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item name="weight" label="权重 0-1" initialValue={0.5}><Input type="number" /></Form.Item>
          <Form.Item name="is_core" label="核心词" valuePropName="checked"><Input type="checkbox" style={{ width: 'auto' }} /></Form.Item>
        </Form>
        <Space.Compact style={{ width: '100%' }}>
          <Input value={aliasV} onChange={(e) => setAliasV(e.target.value)}
                 onPressEnter={() => { if (aliasV.trim()) { setAliases([...aliases, aliasV.trim()]); setAliasV('') } }} />
          <Button onClick={() => { if (aliasV.trim()) { setAliases([...aliases, aliasV.trim()]); setAliasV('') } }}>添加别名</Button>
        </Space.Compact>
        <div style={{ marginTop: 8 }}>{aliases.map((a) => <Tag key={a} closable onClose={() => setAliases(aliases.filter((x) => x !== a))}>{a}</Tag>)}</div>
      </Modal>
    </>
  )
}

function Categories() {
  const toast = message
  const [rows, setRows] = useState(null)
  const [name, setName] = useState('')
  async function load() { setRows(await di.categories()) }
  useEffect(() => { load() }, [])
  async function create() {
    if (!name.trim()) return
    try { await di.createCategory({ name: name.trim() }); setName(''); load(); toast.success('已创建') }
    catch (e) { toast.error(e.message) }
  }
  const cols = [
    { title: '分类路径', dataIndex: 'path', render: (p, r) => (p === '/' ? r.name : p.replace(/^\/+/, '')) },
    { title: '启用', dataIndex: 'enabled', width: 70, render: (v) => (v ? '✅' : '⛔') },
    { title: '', width: 80, render: (_, r) => <Button size="small" danger onClick={async () => { try { await di.deleteCategory(r.id); load() } catch (e) { toast.warning(e.message) } }}>删除</Button> },
  ]
  if (rows === null) return <Spin />
  return (
    <>
      <Space style={{ marginBottom: 10 }}>
        <Input placeholder="新分类名称…" value={name} onChange={(e) => setName(e.target.value)} onPressEnter={create} style={{ width: 240 }} />
        <Button type="primary" size="small" onClick={create}>＋ 创建顶级分类</Button>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>子分类与层级调整请在弹窗表单中维护（此处展示树）</Typography.Text>
      </Space>
      <Table rowKey="id" size="small" columns={cols} dataSource={rows} pagination={false} />
    </>
  )
}

function Templates() {
  const toast = message
  const [rows, setRows] = useState(null)
  async function load() { setRows(await di.attrTemplates()) }
  useEffect(() => { load() }, [])
  if (rows === null) return <Spin />
  return (
    <div>
      {rows.map((t) => (
        <div key={t.id} className="tpl-card">
          <Typography.Text strong>{t.name}</Typography.Text>
          <Table rowKey="id" size="small" style={{ marginTop: 8 }} pagination={false}
                 dataSource={t.definitions}
                 columns={[
                   { title: '编码', dataIndex: 'code', width: 160 },
                   { title: '名称', dataIndex: 'name', width: 140 },
                   { title: '类型', dataIndex: 'value_type', width: 110 },
                   { title: '枚举', render: (_, r) => (r.enum_options || []).join(' / ') || '—' },
                   { title: '必填', dataIndex: 'required', width: 60, render: (v) => (v ? '是' : '否') },
                 ]} />
        </div>
      ))}
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        模板由业务人员在此维护；文档编辑器中动态选择应用，无需修改代码。
      </Typography.Text>
    </div>
  )
}
