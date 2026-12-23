import React, { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Drawer, Empty, Input, Select, Space, Spin, Table, Tag, Timeline, Typography, message } from 'antd'
import { studio } from '../../services/studio.js'

const STATUS_COLOR = { OPEN: 'error', ANALYZING: 'warning', IN_PROGRESS: 'processing',
  PENDING_VALIDATION: 'warning', RESOLVED: 'success', CLOSED: 'default', REOPENED: 'error' }
const NEXT_ACTIONS = {
  OPEN: ['ANALYZING', 'IN_PROGRESS'], ANALYZING: ['IN_PROGRESS', 'PENDING_VALIDATION'],
  IN_PROGRESS: ['PENDING_VALIDATION'], PENDING_VALIDATION: ['RESOLVED', 'IN_PROGRESS'],
  RESOLVED: ['CLOSED'], CLOSED: ['REOPENED'], REOPENED: ['IN_PROGRESS'],
}

export function IssueListPage() {
  const nav = useNavigate()
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const { data: issues = [], isLoading } = useQuery({
    queryKey: ['issues', status, q], queryFn: () => studio.issues({ status, q }), refetchInterval: 20000,
  })
  const columns = [
    { title: 'Case', dataIndex: 'case_no', width: 100, render: (v, r) => <a onClick={() => nav(`/issues/${r.id}`)}>{v}</a> },
    { title: '标题', dataIndex: 'title', ellipsis: true },
    { title: '类型', dataIndex: 'issue_type', width: 180, render: (v) => <Tag>{v}</Tag> },
    { title: '优先级', dataIndex: 'priority', width: 70 },
    { title: '状态', dataIndex: 'status', width: 150, render: (v) => <Tag color={STATUS_COLOR[v]}>{v}</Tag> },
    { title: '来源', dataIndex: 'source', width: 80 },
    { title: '负责人', dataIndex: 'assignee', width: 90, render: (v) => v || '—' },
    { title: '更新时间', dataIndex: 'updated_at', width: 160 },
  ]
  return (
    <div style={{ padding: 16 }}>
      <Space style={{ marginBottom: 12 }} wrap>
        <Input.Search placeholder="搜索问题…" style={{ width: 260 }} value={q} onChange={(e) => setQ(e.target.value)} allowClear />
        <Select style={{ width: 170 }} value={status} onChange={setStatus} allowClear placeholder="全部状态"
                options={Object.keys(STATUS_COLOR).map((s) => ({ value: s, label: s }))} />
        <Button onClick={() => nav('/issues/new')}>＋ 手动创建问题</Button>
      </Space>
      <Table rowKey="id" size="small" columns={columns} dataSource={issues} loading={isLoading}
             pagination={{ pageSize: 15, showTotal: (t) => `共 ${t} 条` }} locale={{ emptyText: '暂无问题（从 Chat 回答反馈或手动创建）' }} />
    </div>
  )
}

export function IssueDetailPage() {
  const { caseId } = useParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = message
  const { data: issue, isLoading } = useQuery({ queryKey: ['issue', caseId], queryFn: () => studio.issue(caseId), enabled: !!caseId && caseId !== 'new' })
  const [comment, setComment] = useState('')
  const [validating, setValidating] = useState(false)

  if (caseId === 'new') return <IssueCreateForm />
  if (isLoading) return <Spin style={{ display: 'block', margin: '80px auto' }} />
  if (!issue) return <Empty description="问题不存在" style={{ margin: 80 }} />

  async function transition(to) {
    try {
      await studio.patchIssue(issue.id, { status: to })
      toast.success(`状态 → ${to}`)
      qc.invalidateQueries({ queryKey: ['issue', caseId] })
    } catch (e) { toast.error(e.message) }
  }

  async function validateOriginal() {
    // 用原问题执行一次真实检索并记录验证（发布后验证）
    setValidating(true)
    try {
      const q = issue.original_question
      const kbIds = issue.run?.scope_kb_ids?.length ? issue.run.scope_kb_ids : undefined
      const r = await fetch('/api/di/retrieval/search', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: q, mode: 'profile_scoped', kb_ids: kbIds, top_k: 5 }),
      }).then((x) => x.json())
      const hit = (r.plan?.candidates || []).some((c) =>
        (issue.expected_document_ids || []).includes(c.title) || (issue.run?.evidences || []).some((e) => e.knowledge_title === c.title && false))
      await studio.validateIssue(issue.id, {
        stage: 'published', query: q,
        result: { status: r.status, top: (r.plan?.candidates || []).slice(0, 5).map((c) => ({ title: c.title, rank: c.rank, score: c.score })) },
        hit_expected: hit || null,
        note: '发布后原问题验证',
      })
      toast.success('验证记录已保存')
      qc.invalidateQueries({ queryKey: ['issue', caseId] })
    } catch (e) { toast.error('验证失败: ' + e.message) }
    finally { setValidating(false) }
  }

  return (
    <div style={{ padding: 16, display: 'grid', gridTemplateColumns: '1fr 400px', gap: 16, height: 'calc(100vh - 48px)', overflow: 'hidden' }}>
      {/* 左：摘要 + 执行上下文 + 验证 */}
      <div style={{ overflow: 'auto' }}>
        <Space style={{ marginBottom: 8 }}>
          <Typography.Text code>{issue.case_no}</Typography.Text>
          <Tag color={STATUS_COLOR[issue.status]}>{issue.status}</Tag>
          <Tag>{issue.issue_type}</Tag>
          <Tag>{issue.priority}</Tag>
          <Tag>来源 {issue.source}</Tag>
        </Space>
        <Typography.Title level={4} style={{ marginTop: 0 }}>{issue.title}</Typography.Title>

        <div className="issue-section">
          <Typography.Text strong>原始问题与回答（不可变事实）</Typography.Text>
          <div className="kv"><span className="k">用户问题</span><span>{issue.original_question}</span></div>
          <pre className="evidence-content" style={{ maxHeight: 160 }}>{issue.original_answer || '（无回答快照）'}</pre>
          {issue.expected_answer && <div className="kv"><span className="k">期望答案</span><span>{issue.expected_answer}</span></div>}
        </div>

        {issue.run && (
          <div className="issue-section">
            <Typography.Text strong>执行上下文（Run 快照）</Typography.Text>
            <div className="kv"><span className="k">生效模式</span><Tag>{issue.run.effective_mode || '-'}</Tag></div>
            <div className="kv"><span className="k">候选文档</span><span>{(issue.run.candidates || []).slice(0, 5).map((c) => `#${c.rank} ${c.title}`).join('；') || '—'}</span></div>
            <div className="kv"><span className="k">Trace</span>
              <span>{issue.run.trace_url ? <a href={issue.run.trace_url} target="_blank" rel="noreferrer">打开 Langfuse ↗</a> : '—'}</span>
            </div>
            <Button size="small" onClick={() => nav(`/developer/retrieval?run=${issue.run_id}`)}>在检索实验室打开（携带历史快照）</Button>
          </div>
        )}

        <div className="issue-section">
          <Typography.Text strong>验证记录（修改前 / 草稿预览 / 发布后）</Typography.Text>
          <Timeline style={{ marginTop: 10 }}
            items={(issue.validations || []).map((v) => ({
              color: v.hit_expected ? 'green' : 'orange',
              children: (<div>
                <Tag style={{ fontSize: 11 }}>{v.stage}</Tag>
                <span className="muted tiny">{v.created_at}</span>
                <div className="muted tiny">查询「{v.query}」 期望命中: {v.hit_expected == null ? '未判定' : String(v.hit_expected)}</div>
                <pre className="evidence-content" style={{ maxHeight: 90 }}>{JSON.stringify(v.result?.top || v.result, null, 1)?.slice(0, 400)}</pre>
              </div>),
            }))} />
          {!issue.validations?.length && <Typography.Text type="secondary" style={{ fontSize: 12 }}>尚无验证记录。知识修复类问题需要验证后才能标记 RESOLVED。</Typography.Text>}
          <Space style={{ marginTop: 8 }}>
            <Button size="small" loading={validating} onClick={validateOriginal}>▶ 执行原问题验证（当前发布版）</Button>
            <Button size="small" onClick={() => nav(`/developer/retrieval?q=${encodeURIComponent(issue.original_question)}`)}>草稿预览验证（Lab）</Button>
          </Space>
        </div>

        <div className="issue-section">
          <Typography.Text strong>活动历史</Typography.Text>
          <Timeline style={{ marginTop: 10 }}
            items={(issue.activities || []).map((a) => ({
              children: (<div><Tag style={{ fontSize: 11 }}>{a.kind}</Tag> {a.content}
                <span className="muted tiny"> · {a.created_at}</span></div>),
            }))} />
          <Space.Compact style={{ width: '100%', marginTop: 8 }}>
            <Input value={comment} onChange={(e) => setComment(e.target.value)} placeholder="添加评论…" />
            <Button onClick={async () => { await studio.patchIssue(issue.id, { comment }); setComment(''); qc.invalidateQueries({ queryKey: ['issue', caseId] }) }}>提交</Button>
          </Space.Compact>
        </div>
      </div>

      {/* 右：处理面板 */}
      <div style={{ borderLeft: '1px solid #E5E7EB', padding: '0 0 0 16px', overflow: 'auto' }}>
        <Typography.Text strong>状态流转</Typography.Text>
        <div style={{ margin: '10px 0' }}>
          {(NEXT_ACTIONS[issue.status] || []).map((to) => (
            <Button key={to} block style={{ marginBottom: 8 }} onClick={() => transition(to)}>
              {issue.status} → {to}
            </Button>
          ))}
        </div>

        <Typography.Text strong>快速处理</Typography.Text>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, margin: '10px 0' }}>
          {(issue.run?.evidences || []).slice(0, 3).map((e) => (
            <Button key={e.chunk_id} size="small" onClick={() => nav(`/knowledge/documents/${e.knowledge_id}/edit`)}>
              编辑知识：{e.knowledge_title?.slice(0, 18)}
            </Button>
          ))}
          <Button size="small" onClick={() => nav(`/knowledge/dictionary?tab=entities`)}>业务词典：补别名</Button>
          <Button size="small" onClick={() => nav(`/developer/retrieval?q=${encodeURIComponent(issue.original_question)}`)}>检索调试</Button>
          {issue.run?.trace_url && <Button size="small" href={issue.run.trace_url} target="_blank">查看 Trace</Button>}
        </div>

        <Typography.Text strong>回归评测集</Typography.Text>
        <div style={{ margin: '10px 0' }}>
          {issue.regression_added
            ? <Tag color="success">已加入回归评测集</Tag>
            : <Button size="small" onClick={async () => {
                await studio.patchIssue(issue.id, { regression_added: true })
                toast.success('已加入回归评测集（含原问题/期望/知识版本）')
                qc.invalidateQueries({ queryKey: ['issue', caseId] })
              }}>加入回归评测集</Button>}
        </div>

        {issue.resolution_summary && (
          <><Typography.Text strong>解决说明</Typography.Text>
            <div className="muted" style={{ fontSize: 13 }}>{issue.resolution_summary}</div></>
        )}
      </div>
    </div>
  )
}

function IssueCreateForm() {
  const nav = useNavigate()
  const toast = message
  const [form, setForm] = useState({ title: '', issue_type: 'OTHER', priority: 'P2', original_question: '', expected_answer: '', description: '' })
  const [saving, setSaving] = useState(false)
  return (
    <div style={{ padding: 24, maxWidth: 640 }}>
      <Typography.Title level={4}>手动创建问题</Typography.Title>
      <label>标题<Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></label>
      <label style={{ display: 'block', marginTop: 10 }}>类型
        <Select style={{ width: '100%' }} value={form.issue_type} onChange={(v) => setForm({ ...form, issue_type: v })}
                options={[['DOCUMENT_MISS','检索未命中'],['WRONG_PRODUCT','产品匹配错误'],['KEYWORD_MISS','关键词缺失'],['KNOWLEDGE_GAP','知识缺失'],['OTHER','其他']].map(([v,l])=>({value:v,label:l}))} />
      </label>
      <label style={{ display: 'block', marginTop: 10 }}>原始问题<Input value={form.original_question} onChange={(e) => setForm({ ...form, original_question: e.target.value })} /></label>
      <label style={{ display: 'block', marginTop: 10 }}>期望答案<Input.TextArea rows={2} value={form.expected_answer} onChange={(e) => setForm({ ...form, expected_answer: e.target.value })} /></label>
      <label style={{ display: 'block', marginTop: 10 }}>说明<Input.TextArea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>
      <Space style={{ marginTop: 14 }}>
        <Button loading={saving} type="primary" onClick={async () => {
          setSaving(true)
          try {
            const r = await studio.createIssue(form)
            toast.success(`已创建 ${r.case_no}`)
            nav(`/issues/${r.id}`)
          } catch (e) { toast.error(e.message) } finally { setSaving(false) }
        }}>创建</Button>
        <Button onClick={() => nav('/issues')}>取消</Button>
      </Space>
    </div>
  )
}
