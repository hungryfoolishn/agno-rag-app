import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Button, Drawer, Empty, Input, Select, Space, Spin, Tag, Typography, message } from 'antd'
import { FileText, FileSearch, Activity, Flag, X } from 'lucide-react'
import { studio } from '../../services/studio.js'
import { useUIStore } from '../../stores/ui.js'

const TABS = [
  { key: 'evidence', icon: FileText, label: '知识依据' },
  { key: 'retrieval', icon: FileSearch, label: '检索过程' },
  { key: 'execution', icon: Activity, label: '执行过程' },
  { key: 'feedback', icon: Flag, label: '反馈与问题' },
]

/** 右侧上下文面板：证据 / 检索过程 / 执行过程 / 反馈与问题 */
export default function ContextPanel({ onNavigateEditor }) {
  const nav = useNavigate()
  const { contextPanel, closeContextPanel, setContextTab, openContextPanel } = useUIStore()
  const { open, tab, run: panelRun } = contextPanel
  const [runId, setRunId] = useState(null)

  useEffect(() => {
    if (panelRun?.sessionId && panelRun?.messageId && !panelRun.runData) {
      // 从消息 ID 解析 run 快照
      studio.messageContext(panelRun.messageId, panelRun.sessionId)
        .then((r) => setRunId(r.id))
        .catch(() => setRunId(null))
    } else if (panelRun?.runData) {
      setRunId(panelRun.runData.id)
    }
  }, [panelRun])

  const { data: run, isLoading } = useQuery({
    queryKey: ['run', runId], queryFn: () => studio.run(runId),
    enabled: !!runId,
  })

  return (
    <Drawer
      open={open}
      onClose={closeContextPanel}
      width={480}
      closeIcon={<X size={16} />}
      title={<Space>{TABS.find((t) => t.key === tab)?.icon && React.createElement(TABS.find((t) => t.key === tab).icon, { size: 14 })}{TABS.find((t) => t.key === tab)?.label}</Space>}
      styles={{ body: { padding: '12px 16px' } }}
    >
      <Space style={{ marginBottom: 12 }}>
        {TABS.map((t) => (
          <Button key={t.key} size="small" type={tab === t.key ? 'primary' : 'default'}
                  onClick={() => setContextTab(t.key)}>{t.label}</Button>
        ))}
      </Space>

      {isLoading && <Spin />}
      {!runId && tab !== 'feedback' && <Empty description="该消息暂无执行快照（历史消息或旧会话）" image={Empty.PRESENTED_IMAGE_SIMPLE} />}

      {run && tab === 'evidence' && <EvidenceTab run={run} nav={nav} onNavigateEditor={onNavigateEditor} />}
      {run && tab === 'retrieval' && <RetrievalTab run={run} nav={nav} />}
      {run && tab === 'execution' && <ExecutionTab run={run} />}
      {tab === 'feedback' && <FeedbackTab run={run} nav={nav} />}
    </Drawer>
  )
}

function EvidenceTab({ run, nav }) {
  const evs = run.evidences || []
  const cited = (run.citations || [])
  return (
    <div>
      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
        最终回答实际引用的证据（编号与正文一致）：
      </Typography.Text>
      {cited.length === 0 && <Empty description="本次回答未产生引用" image={Empty.PRESENTED_IMAGE_SIMPLE} />}
      {cited.map((c) => {
        const ev = evs.find((e) => e.citation_no === c.index) || {}
        return (
          <div key={c.index} className="evidence-v2">
            <div className="evidence-head-v2">
              <span className="c-idx">[{c.index}]</span>
              <b>{c.source || ev.knowledge_title}</b>
              <Tag style={{ fontSize: 11 }}>{Math.round((c.score || 0) * 100)}%</Tag>
            </div>
            <pre className="evidence-content">{ev.content_head || c.content || '（内容未缓存，请查看原文）'}</pre>
            <Space size={4}>
              {ev.knowledge_id && (
                <Button size="small" onClick={() => nav(`/knowledge/documents/${ev.knowledge_id}`)}>查看原文</Button>
              )}
              {ev.knowledge_id && (
                <Button size="small" onClick={() => nav(`/knowledge/documents/${ev.knowledge_id}/edit`)}>编辑知识描述</Button>
              )}
            </Space>
          </div>
        )
      })}
      {evs.length > cited.length && (
        <>
          <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', margin: '12px 0 6px' }}>
            检索召回但未被最终引用的候选（{evs.length - cited.length}）：
          </Typography.Text>
          {evs.filter((e) => !cited.some((c) => c.index === e.citation_no)).map((e) => (
            <div key={e.chunk_id} className="evidence-v2 dim">
              <div className="evidence-head-v2"><b>{e.knowledge_title || '未知'}</b><Tag style={{ fontSize: 11 }}>{Math.round((e.score || 0) * 100)}%</Tag></div>
              <pre className="evidence-content">{e.content_head}</pre>
            </div>
          ))}
        </>
      )}
    </div>
  )
}

function RetrievalTab({ run, nav }) {
  const plan = run.candidates ? { analysis: {}, candidates: run.candidates } : {}
  return (
    <div>
      <div className="kv"><span className="k">原始问题</span><span>{run.original_query}</span></div>
      <div className="kv"><span className="k">生效模式</span><Tag>{run.effective_mode || run.retrieval_mode || '-'}</Tag></div>
      <div className="kv"><span className="k">检索范围</span><span>{(run.scope_kb_ids || []).map((k) => k.slice(0, 8) + '…').join(', ') || '全库'}</span></div>
      <div className="kv"><span className="k">降级原因</span><span>{run.fallback_reason || '无'}</span></div>
      <div className="kv"><span className="k">耗时</span><span>文档级 {run.elapsed_ms?.doc_ms ?? '—'}ms · 正文 {run.elapsed_ms?.content_ms ?? '—'}ms</span></div>
      <Typography.Text strong style={{ display: 'block', margin: '10px 0 6px' }}>文档候选（{plan.candidates.length}）</Typography.Text>
      {plan.candidates.map((c) => (
        <div key={c.rank} className="cand-v2">
          <span className="c-rank">#{c.rank}</span>
          <span className="c-title">{c.title}</span>
          <span className="c-score">{(c.score || 0).toFixed(4)}</span>
          <div className="muted tiny">{(c.reasons || []).join('；') || '—'}</div>
        </div>
      ))}
      <Button block style={{ marginTop: 12 }} onClick={() => nav(`/developer/retrieval?q=${encodeURIComponent(run.original_query)}&mode=profile_scoped`)}>
        在检索实验室打开（自动带入原问题）
      </Button>
    </div>
  )
}

function ExecutionTab({ run }) {
  const steps = [
    { name: 'Agent Run', t: 0, detail: `会话 ${run.session_id?.slice(0, 8)}…` },
    { name: '检索（weknora_search）', t: run.elapsed_ms?.doc_ms, detail: `模式 ${run.effective_mode || '-'} · 候选 ${(run.candidates || []).length}` },
    { name: '正文检索（WeKnora hybrid）', t: run.elapsed_ms?.content_ms, detail: `证据 ${(run.evidences || []).length} 条` },
    { name: '答案生成', t: null, detail: `回答 ${Math.round((run.answer_text || '').length / 3)} 字（约）` },
  ]
  return (
    <div className="exec-steps">
      {steps.map((s, i) => (
        <div key={i} className="exec-step">
          <div className="exec-dot" />
          <div className="exec-body">
            <div><b>{s.name}</b>{s.t != null && <span className="muted tiny"> · {s.t}ms</span>}</div>
            <div className="muted tiny">{s.detail}</div>
          </div>
        </div>
      ))}
      {run.trace_url && (
        <Button block style={{ marginTop: 12 }} href={run.trace_url} target="_blank">
          在 Langfuse 打开完整 Trace ↗
        </Button>
      )}
      {!run.trace_url && <Typography.Text type="secondary">Trace 未启用或未生成</Typography.Text>}
    </div>
  )
}

const FEEDBACK_TYPES = [
  ['WRONG_PRODUCT', '产品匹配错误'], ['WRONG_EVIDENCE', '引用了错误文档'], ['KNOWLEDGE_GAP', '知识不完整'],
  ['OUTDATED_KNOWLEDGE', '知识已经过期'], ['AMBIGUOUS_QUERY', '应当追问'], ['DOCUMENT_MISS', '检索未命中'],
  ['ANSWER_GROUNDING_FAILURE', '回答缺乏依据'], ['TOOL_FAILURE', '工具调用错误'], ['SLOW_RESPONSE', '响应过慢'], ['OTHER', '其他问题'],
]

function FeedbackTab({ run, nav }) {
  const [type, setType] = useState('WRONG_PRODUCT')
  const [desc, setDesc] = useState('')
  const [expected, setExpected] = useState('')
  const [saving, setSaving] = useState(false)
  const ok = message

  async function submit() {
    setSaving(true)
    try {
      const r = await studio.createIssue({
        title: (run?.original_query || '问题反馈').slice(0, 60),
        description: desc,
        issue_type: type,
        priority: 'P2',
        source: 'chat',
        session_id: run?.session_id || null,
        run_id: run?.id || null,
        message_id: run?.assistant_message_id || null,
        trace_id: run?.trace_id || null,
        original_question: run?.original_query || '',
        original_answer: run?.answer_text || '',
        expected_answer: expected,
        kb_id: run?.scope_kb_ids?.[0] || null,
      })
      ok.success(`问题 ${r.case_no} 已创建`)
      nav(`/issues/${r.id}`)
    } catch (e) {
      ok.error('创建失败: ' + e.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div>
      <Typography.Text strong>问题类型</Typography.Text>
      <Select style={{ width: '100%', marginTop: 6 }} value={type} onChange={setType}
              options={FEEDBACK_TYPES.map(([v, l]) => ({ value: v, label: l }))} />
      <Typography.Text strong style={{ display: 'block', margin: '12px 0 6px' }}>问题说明</Typography.Text>
      <Input.TextArea rows={3} value={desc} onChange={(e) => setDesc(e.target.value)}
                      placeholder="描述哪里不符合预期…" />
      <Typography.Text strong style={{ display: 'block', margin: '12px 0 6px' }}>期望的正确答案（可选）</Typography.Text>
      <Input.TextArea rows={2} value={expected} onChange={(e) => setExpected(e.target.value)} />
      <Typography.Text type="secondary" style={{ fontSize: 12, display: 'block', margin: '10px 0' }}>
        创建问题时将自动关联：会话、消息、Run 快照、Trace、检索候选与知识版本。
      </Typography.Text>
      <Button type="primary" block loading={saving} onClick={submit} disabled={!desc.trim() && !expected.trim()}>
        创建 Bad Case
      </Button>
    </div>
  )
}
