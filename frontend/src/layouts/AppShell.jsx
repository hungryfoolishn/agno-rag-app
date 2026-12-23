import React from 'react'
import { Layout, Menu, Tooltip, Tag, Typography } from 'antd'
import { MessageSquareText, BookOpen, TerminalSquare, Bug, Settings, ChevronLeft, ChevronRight } from 'lucide-react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { studio } from '../services/studio.js'
import { useUIStore } from '../stores/ui.js'

const { Sider, Header, Content } = Layout

const NAV = [
  { key: '/chat', icon: MessageSquareText, label: '智能问答' },
  { key: '/knowledge', icon: BookOpen, label: '知识中心' },
  { key: '/developer', icon: TerminalSquare, label: '调试中心' },
  { key: '/issues', icon: Bug, label: '问题中心' },
  { key: '/settings', icon: Settings, label: '系统设置' },
]

export default function AppShell() {
  const nav = useNavigate()
  const loc = useLocation()
  const { siderCollapsed, toggleSider } = useUIStore()
  const { data: ctx } = useQuery({ queryKey: ['studio-context'], queryFn: studio.context, staleTime: 60000 })

  const selected = '/' + (loc.pathname.split('/')[1] || 'chat')

  return (
    <Layout style={{ minHeight: '100vh', background: '#F7F8FA' }}>
      <Sider
        width={208}
        collapsedWidth={60}
        collapsed={siderCollapsed}
        style={{ background: '#0F1729' }}
      >
        <div style={{ padding: '14px 12px', borderBottom: '1px solid #1E293B', overflow: 'hidden' }}>
          <Typography.Text strong style={{ color: '#E2E8F0', fontSize: 13, whiteSpace: siderCollapsed ? 'nowrap' : 'normal' }}>
            {siderCollapsed ? 'UR' : 'UR Intelligence Studio'}
          </Typography.Text>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          inlineCollapsed={siderCollapsed}
          selectedKeys={[selected]}
          onClick={({ key }) => nav(key)}
          items={NAV.map((n) => ({ key: n.key, icon: <n.icon size={16} />, label: n.label }))}
          style={{ background: 'transparent', borderInlineEnd: 'none', paddingTop: 8 }}
        />
        <div style={{ position: 'absolute', bottom: 12, width: '100%', padding: '0 8px' }}>
          <div style={{ color: '#64748B', fontSize: 12, padding: '6px 10px' }}>
            {siderCollapsed ? 'ⓘ' : (
              <>
                <div>服务状态</div>
                <div style={{ marginTop: 4 }}>
                  <Tag color={ctx?.trace_available ? 'success' : 'warning'} style={{ fontSize: 11 }}>
                    Trace {ctx?.trace_available ? '可用' : '降级'}
                  </Tag>
                  <Tag color={ctx?.rag_available ? 'success' : 'error'} style={{ fontSize: 11 }}>
                    RAG {ctx?.rag_available ? '可用' : '未配置'}
                  </Tag>
                </div>
                <div style={{ marginTop: 6, color: '#94A3B8' }}>工作空间: {ctx?.scope?.config_name || 'default'}</div>
              </>
            )}
          </div>
        </div>
      </Sider>
      <Layout style={{ background: '#F7F8FA' }}>
        <Header style={{
          background: '#fff', borderBottom: '1px solid #E5E7EB', padding: '0 16px',
          display: 'flex', alignItems: 'center', gap: 12, height: 48, lineHeight: '48px',
        }}>
          <Tooltip title={siderCollapsed ? '展开导航' : '折叠导航'}>
            <button className="shell-toggle" onClick={toggleSider}>
              {siderCollapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
            </button>
          </Tooltip>
          <Typography.Text strong style={{ fontSize: 14 }}>
            {NAV.find((n) => n.key === selected)?.label || 'UR Intelligence Studio'}
          </Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12, marginLeft: 'auto' }}>
            {ctx?.service || 'UR Intelligence Studio'} · 模式 {ctx?.retrieval?.default_mode || '-'} ·
            索引 <span style={{ color: ctx?.retrieval?.index_ready ? '#16A34A' : '#D97706' }}>
              {ctx?.retrieval?.index_ready ? 'READY' : '未就绪'}
            </span>
          </Typography.Text>
        </Header>
        <Content style={{ padding: 0, minHeight: 'calc(100vh - 48px)', overflow: 'hidden' }}>
          <Outlet context={ctx} />
        </Content>
      </Layout>
    </Layout>
  )
}
