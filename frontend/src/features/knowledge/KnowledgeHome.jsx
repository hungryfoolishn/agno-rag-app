import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Card, Empty, Spin, Typography } from 'antd'
import { BookOpen } from 'lucide-react'
import { studio } from '../../services/studio.js'
import { useUIStore } from '../../stores/ui.js'

export default function KnowledgeHome() {
  const nav = useNavigate()
  const setCurrentKbId = useUIStore((s) => s.setCurrentKbId)
  const { data: ctx, isLoading } = useQuery({ queryKey: ['studio-context'], queryFn: studio.context })
  if (isLoading) return <Spin style={{ display: 'block', margin: '80px auto' }} />
  const kbs = ctx?.knowledge_bases || []
  return (
    <div style={{ padding: 24, maxWidth: 1200, margin: '0 auto' }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>知识中心</Typography.Title>
      <Typography.Text type="secondary">选择一个知识库进入知识空间（文档 / 业务词典 / 检索验证 / 发布记录）</Typography.Text>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: 16, marginTop: 20 }}>
        {kbs.map((kb) => (
          <Card key={kb.id} hoverable onClick={() => { setCurrentKbId(kb.id); nav(`/knowledge/${kb.id}/documents`) }}>
            <Card.Meta
              avatar={<BookOpen size={22} style={{ color: '#2563EB' }} />}
              title={kb.name || kb.id.slice(0, 8) + '…'}
              description={kb.description || '（无描述）'}
            />
          </Card>
        ))}
      </div>
      {!kbs.length && <Empty description="未发现知识库（请检查 WeKnora 同步）" />}
    </div>
  )
}
