import React, { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Button, Input, Select, Table, Tag, Typography, Upload, message } from 'antd'
import { RefreshCw, Upload as UploadIcon } from 'lucide-react'
import { studio } from '../../services/studio.js'
import { di } from '../../services/di.js'
import { useUIStore } from '../../stores/ui.js'

const KB_DOC_MENU = [
  { key: 'documents', label: '文档' },
  { key: 'dictionary', label: '业务词典' },
  { key: 'lab', label: '检索验证' },
  { key: 'releases', label: '发布记录' },
]

export function KbSubNav({ active }) {
  const nav = useNavigate()
  const { kbId } = useParams()
  const { data: ctx } = useQuery({ queryKey: ['studio-context'], queryFn: studio.context, staleTime: 60000 })
  const kbName = ctx?.knowledge_bases?.find((k) => k.id === kbId)?.name || kbId?.slice(0, 8)
  return (
    <div className="kb-subnav">
      <div className="kb-subnav-inner">
        <Typography.Text strong style={{ marginRight: 16 }}>{kbName}</Typography.Text>
        {KB_DOC_MENU.map((m) => (
          <Button key={m.key} type={active === m.key ? 'primary' : 'text'} size="small"
                  onClick={() => nav(`/knowledge/${kbId}/${m.key}`)}>{m.label}</Button>
        ))}
        <Tag style={{ marginLeft: 'auto', fontSize: 11 }}>知识库 {kbId?.slice(0, 8)}…</Tag>
      </div>
    </div>
  )
}

export default function DocumentsPage() {
  const { kbId } = useParams()
  const nav = useNavigate()
  const [q, setQ] = useState('')
  const [statusF, setStatusF] = useState('')
  const { data: docs = [], isLoading, refetch, isFetching } = useQuery({
    queryKey: ['di-documents'], queryFn: () => di.documents(true), refetchInterval: 30000,
  })
  const { data: profiles } = useQuery({ queryKey: ['di-profiles-lite'], queryFn: async () => {
    const all = await Promise.all((await di.documents(true)).map(async (d) => {
      try { return [d.document_id, await di.profile(d.document_id)] } catch { return [d.document_id, null] }
    }))
    return Object.fromEntries(all)
  }, enabled: docs.length > 0 })

  const rows = useMemo(() => docs
    .filter((d) => d.knowledge_base_id === kbId)
    .filter((d) => !q || (d.title || '').toLowerCase().includes(q.toLowerCase()))
    .filter((d) => !statusF || d.enable_status === statusF)
    .map((d) => ({ ...d, profile: profiles?.[d.document_id] })), [docs, profiles, q, statusF, kbId])

  const columns = [
    { title: '文档名称', dataIndex: 'title', render: (t, r) => (
      <a onClick={() => nav(`/knowledge/${kbId}/documents/${r.document_id}/edit`)}>{t}</a>) },
    { title: '解析', dataIndex: 'parse_status', width: 100, render: (v) => <Tag color={v === 'completed' ? 'success' : v === 'failed' ? 'error' : 'processing'}>{v}</Tag> },
    { title: '知识描述', width: 120, render: (_, r) => {
      const s = r.profile?.status || 'NOT_CREATED'
      const color = { PUBLISHED: 'success', DRAFT: 'warning', NOT_CREATED: 'default', DISABLED: 'default' }[s] || 'default'
      return <Tag color={color}>{s}</Tag>
    }},
    { title: '版本', width: 70, render: (_, r) => r.profile?.version_no ? `v${r.profile.version_no}` : '—' },
    { title: '关键词', width: 70, render: (_, r) => (r.profile?.keywords || []).length },
    { title: '启用', dataIndex: 'enable_status', width: 80, render: (v) => <Tag color={v === 'enabled' ? 'success' : 'default'}>{v}</Tag> },
    { title: '操作', width: 150, render: (_, r) => (
      <Button size="small" onClick={() => nav(`/knowledge/${kbId}/documents/${r.document_id}/edit`)}>编辑知识</Button>
    )},
  ]

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 48px)' }}>
      <KbSubNav active="documents" />
      <div style={{ padding: 16, overflow: 'auto' }}>
        <div className="filter-bar">
          <Input.Search placeholder="搜索文档名称…" style={{ width: 240 }} value={q} onChange={(e) => setQ(e.target.value)} allowClear />
          <Select style={{ width: 130 }} value={statusF} onChange={setStatusF}
                  options={[{ value: '', label: '全部状态' }, { value: 'enabled', label: '已启用' }, { value: 'disabled', label: '已停用' }]} />
          <Button icon={<RefreshCw size={13} />} onClick={() => { di.sync().then(refetch) }} loading={isFetching}>同步 WeKnora</Button>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>共 {rows.length} 份</Typography.Text>
          <Upload
            showUploadList={false}
            customRequest={async ({ file, onSuccess, onError }) => {
              const fd = new FormData()
              fd.append('file', file)
              try {
                const resp = await fetch(`/api/studio/documents/upload?kb_id=${kbId}`, {
                  method: 'POST', body: fd, headers: { 'X-DI-Token': localStorage.getItem('di_token') || '' },
                })
                if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
                onSuccess()
                message.success(`${file.name} 已上传，解析完成后请点击「同步 WeKnora」`)
                setTimeout(() => di.sync().then(refetch), 1500)
              } catch (e) { onError(e); message.error('上传失败: ' + e.message) }
            }}
          >
            <Button icon={<UploadIcon size={13} />}>上传文档</Button>
          </Upload>
        </div>
        <Table rowKey="document_id" columns={columns} dataSource={rows} loading={isLoading}
               pagination={{ pageSize: 15, showTotal: (t) => `共 ${t} 条` }} size="middle" />
      </div>
    </div>
  )
}

import { Tooltip } from 'antd'
