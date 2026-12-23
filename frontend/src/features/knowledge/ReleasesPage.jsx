import React from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Table, Tag, Typography } from 'antd'
import { di } from '../../services/di.js'
import { KbSubNav } from './DocumentsPage.jsx'

/** 发布记录：全库文档的版本链一览 */
export default function ReleasesPage() {
  const { kbId } = useParams()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const focusDoc = params.get('doc')
  const { data: docs = [], isLoading } = useQuery({ queryKey: ['di-documents'], queryFn: () => di.documents(true) })
  const rows = []
  for (const d of docs.filter((x) => x.knowledge_base_id === kbId)) {
    // 版本信息来自 profile 快查（statuses/version），详情点进编辑器版本 Tab
    rows.push({
      document_id: d.document_id,
      title: d.title,
      status: d.profile?.status || 'NOT_CREATED',
      version_no: d.profile?.version_no,
      source_status: d.profile?.source_status || 'OK',
    })
  }
  const sorted = [...rows].sort((a, b) => (b.version_no || 0) - (a.version_no || 0))
  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 48px)' }}>
      <KbSubNav active="releases" />
      <div style={{ padding: 16, overflow: 'auto' }}>
        <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 10 }}>
          发布记录（版本历史详情在文档编辑器的「版本历史」面板；回滚生成新版本，append-only）
        </Typography.Text>
        <Table rowKey="document_id" size="small" loading={isLoading}
               dataSource={sorted}
               pagination={{ pageSize: 15 }}
               columns={[
                 { title: '文档', dataIndex: 'title', defaultSortOrder: undefined,
                   render: (t, r) => <a onClick={() => nav(`/knowledge/${kbId}/documents/${r.document_id}/edit`)}>{t}</a> },
                 { title: '发布版本', dataIndex: 'version_no', width: 100, render: (v) => v ? `v${v}` : '—',
                   sorter: (a, b) => (a.version_no || 0) - (b.version_no || 0), defaultSortOrder: 'descend' },
                 { title: '描述状态', dataIndex: 'status', width: 130, render: (v) => <Tag color={v === 'PUBLISHED' ? 'success' : 'warning'}>{v}</Tag> },
                 { title: '原文状态', dataIndex: 'source_status', width: 130, render: (v) => v === 'OK' ? <Tag>OK</Tag> : <Tag color="error">{v}</Tag> },
                 { title: '操作', width: 120, render: (_, r) => (
                   <Button size="small" onClick={() => nav(`/knowledge/${kbId}/documents/${r.document_id}/edit`)}>版本历史</Button>) },
               ]} />
      </div>
    </div>
  )
}
