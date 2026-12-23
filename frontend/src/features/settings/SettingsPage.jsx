import React from 'react'
import { useQuery } from '@tanstack/react-query'
import { Alert, Card, Space, Tag, Typography } from 'antd'
import { studio } from '../../services/studio.js'

export default function SettingsPage() {
  const { data: ctx, isLoading } = useQuery({ queryKey: ['studio-context'], queryFn: studio.context })
  if (isLoading) return null
  return (
    <div style={{ padding: 24, maxWidth: 760 }}>
      <Typography.Title level={4} style={{ marginTop: 0 }}>系统设置与服务状态</Typography.Title>
      <Card size="small" title="服务状态（真实数据）" style={{ marginBottom: 14 }}>
        <div className="kv"><span className="k">RAG 检索</span>
          <Tag color={ctx?.rag_available ? 'success' : 'error'}>{ctx?.rag_available ? '可用' : '未配置'}</Tag></div>
        <div className="kv"><span className="k">Langfuse 追踪</span>
          <Tag color={ctx?.trace_available ? 'success' : 'warning'}>{ctx?.trace_available ? '可用' : '未配置'}</Tag></div>
        <div className="kv"><span className="k">描述向量索引</span>
          <Tag color={ctx?.retrieval?.index_ready ? 'success' : 'warning'}>{ctx?.retrieval?.index_ready ? 'READY' : '未就绪'}</Tag></div>
        <div className="kv"><span className="k">默认检索模式</span><Tag>{ctx?.retrieval?.default_mode || '-'}</Tag></div>
        <div className="kv"><span className="k">知识范围</span><span>{ctx?.scope?.config_name}（{ctx?.scope?.scope_type}）</span></div>
      </Card>
      <Card size="small" title="高级入口（原生管理界面）" style={{ marginBottom: 14 }}>
        <Space direction="vertical">
          {ctx?.links?.langfuse && (
            <>
              <a href="/api/studio/langfuse/sso">Langfuse 管理界面（自动登录）↗</a>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>首次点击自动写入登录态</Typography.Text>
            </>
          )}
          <a href={`http://${window.location.hostname}:8063`} target="_blank" rel="noreferrer">WeKnora 管理界面 ↗</a>
        </Space>
      </Card>
      <Card size="small" title="管理令牌（写操作鉴权）">
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          知识写操作（编辑/发布/问题管理）需要 X-DI-Token 管理令牌（由部署方下发，存于浏览器本地，不在服务端代码中）。
          本演示环境令牌已预置；生产环境接入正式认证体系后此处移除。
        </Typography.Text>
      </Card>
      {!ctx?.trace_available && <Alert type="warning" message="Langfuse 未配置：检索与知识维护不受影响，Trace 视图将显示降级提示。" />}
    </div>
  )
}
