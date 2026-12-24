import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Collapse, Input, Select, Space, Spin, Tag, Typography, message } from 'antd'
import { Sparkles, Save, Rocket, History, PanelLeftClose } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { studio } from '../../services/studio.js'
import { di } from '../../services/di.js'
import { KbSubNav } from './DocumentsPage.jsx'

/** 双栏文档知识编辑器：左原文 / 右知识维护（修复 V1 模板硬编码） */
export default function DocumentEditorV2() {
  const { kbId, documentId } = useParams()
  const [params] = useSearchParams()
  const nav = useNavigate()
  const qc = useQueryClient()
  const toast = message
  const [showLeft, setShowLeft] = useState(true)
  const [profile, setProfile] = useState(null)
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [enriching, setEnriching] = useState(false)
  const [suggestion, setSuggestion] = useState(null)
  const [highlight, setHighlight] = useState(params.get('chunk') || '')

  const { data: preview, isLoading: pvLoading } = useQuery({
    queryKey: ['doc-preview', documentId], queryFn: () => studio.docPreview(documentId), enabled: showLeft,
  })
  const { data: sections } = useQuery({
    queryKey: ['di-sections', documentId], queryFn: () => di.sections(documentId),
  })
  const { data: templates = [] } = useQuery({ queryKey: ['di-templates'], queryFn: () => di.attrTemplates() })
  const { data: categories = [] } = useQuery({ queryKey: ['di-categories'], queryFn: () => di.categories() })
  const { data: entities = [] } = useQuery({ queryKey: ['di-entities'], queryFn: () => di.entities() })
  const { data: questions = [] } = useQuery({ queryKey: ['di-questions', documentId], queryFn: () => di.questions(documentId) })
  const { data: versions = [] } = useQuery({ queryKey: ['di-versions', documentId], queryFn: () => di.versions(documentId) })

  useEffect(() => {
    di.profile(documentId).then((p) => { setProfile(p); setDirty(false) }).catch((e) => toast.error(e.message))
  }, [documentId])

  function patch(changes) { setProfile((p) => ({ ...p, ...changes })); setDirty(true) }

  async function save() {
    setSaving(true)
    try {
      const payload = {
        document_id: documentId,
        identity: profile.identity || { knowledge_base_id: profile.source?.knowledge_base_id, knowledge_id: profile.source?.knowledge_id },
        title: profile.title || '',
        category_id: profile.category_id || null,
        document_type: profile.document_type || '',
        tags: profile.tags || [],
        entities: profile.entities || [],
        keywords: (profile.keywords || []).map((k) => typeof k === 'string' ? { text: k } : k),
        summary: profile.summary || '',
        attributes: profile.attributes || {},
        status: profile.status || 'DRAFT',
      }
      const r = await di.saveProfile(documentId, payload, profile.base_updated_at)
      setProfile((p) => ({ ...p, base_updated_at: r.base_updated_at }))
      setDirty(false)
      toast.success('草稿已保存')
      qc.invalidateQueries({ queryKey: ['di-profiles-lite'] })
    } catch (e) {
      toast.error(String(e.message).includes('CONFLICT') ? '已被他人修改，请刷新' : '保存失败: ' + e.message)
    } finally { setSaving(false) }
  }

  async function doPublish() {
    if (!profile.summary || !(profile.keywords || []).length) { toast.warning('发布需要摘要 + ≥1 个关键词'); return }
    if (dirty) { toast.info('请先保存草稿'); return }
    try {
      const r = await di.publish(documentId, profile.base_updated_at)
      toast.success(`已发布 v${r.version_no}，索引更新中（READY 前不参与正式检索）`)
      qc.invalidateQueries({ queryKey: ['di-versions', documentId] })
    } catch (e) { toast.error('发布失败: ' + e.message) }
  }

  async function doEnrich() {
    setEnriching(true)
    try {
      const sug = await di.enrich(documentId)
      setSuggestion(sug)
    } catch (e) { toast.error('AI 生成失败: ' + e.message) }
    finally { setEnriching(false) }
  }

  if (!profile) return <Spin style={{ display: 'block', margin: '80px auto' }} />
  // 动态模板：按用户选择应用（修复 V1 硬编码）
  const templateOptions = templates.map((t) => ({ value: t.id, label: t.name }))
  const tplId = profile.attribute_template_id || null
  const template = templates.find((t) => t.id === tplId)
  const attrDefs = template?.definitions || []

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: 'calc(100vh - 48px)' }}>
      <KbSubNav active="documents" />
      <div className="editor-toolbar">
        <Typography.Text strong ellipsis style={{ maxWidth: 260 }}>{profile.title}</Typography.Text>
        <Tag color={profile.status === 'PUBLISHED' ? 'success' : 'warning'}>{profile.status}</Tag>
        {profile.version_no ? <Tag>v{profile.version_no}</Tag> : null}
        {profile.source_status && profile.source_status !== 'OK' && <Tag color="error">{profile.source_status}</Tag>}
        {dirty && <Typography.Text type="warning" style={{ fontSize: 12 }}>● 未保存</Typography.Text>}
        <Space style={{ marginLeft: 'auto' }}>
          <Button icon={<PanelLeftClose size={13} />} onClick={() => setShowLeft(!showLeft)}>{showLeft ? '收起原文' : '展开原文'}</Button>
          <Button icon={<Sparkles size={13} />} onClick={doEnrich} loading={enriching}>AI 辅助</Button>
          <Button icon={<Save size={13} />} onClick={save} loading={saving}>保存草稿</Button>
          <Button type="primary" icon={<Rocket size={13} />} onClick={doPublish}>发布</Button>
          <Button icon={<History size={13} />}
                  onClick={() => nav(`/knowledge/${kbId}/releases?doc=${documentId}`)}>版本</Button>
        </Space>
      </div>
      <div style={{ flex: 1, display: 'flex', minHeight: 0 }}>
        {showLeft && (
          <div className="doc-left">
            <Collapse size="small" items={[{
              key: 'toc', label: '章节结构',
              children: <ul className="section-tree-v2">
                {(sections?.sections || []).map((s) => (
                  <li key={s.section_id} style={{ paddingLeft: (s.heading_level - 1) * 14 }}>{s.title}</li>
                ))}
                {!sections?.sections?.length && <li className="muted">结构不可用（文档级检索仍可用）</li>}
              </ul>,
            }]} />
            <div className="doc-md">
              <Typography.Text type="secondary" style={{ fontSize: 11 }}>
                解析结果预览 · revision {preview?.source_revision?.slice(0, 20)}…
              </Typography.Text>
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{preview?.markdown || '（加载中或无内容）'}</ReactMarkdown>
            </div>
          </div>
        )}
        <div className="doc-right">
          <Collapse defaultActiveKey={['knowledge']} items={[
            { key: 'basic', label: '基础信息', children: (
              <div className="form-grid-v2">
                <label>业务分类
                  <Select style={{ width: '100%' }} value={profile.category_id || undefined}
                          onChange={(v) => patch({ category_id: v })}
                          options={categories.map((c) => ({ value: c.id, label: c.path === '/' ? c.name : c.path.replace(/^\/+/, '') }))}
                          allowClear placeholder="（未设置）" />
                </label>
                <label>文档类型<Input value={profile.document_type || ''} onChange={(e) => patch({ document_type: e.target.value })} /></label>
                <label style={{ gridColumn: '1 / -1' }}>标签（逗号分隔）
                  <Input value={(profile.tags || []).join(', ')}
                         onChange={(e) => patch({ tags: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })} />
                </label>
                <label style={{ gridColumn: '1 / -1' }}>属性模板（动态应用）
                  <Select style={{ width: '100%' }} value={tplId} options={templateOptions}
                          onChange={(v) => patch({ attribute_template_id: v })} placeholder="（未选择模板）" allowClear />
                </label>
                {attrDefs.map((d) => (
                  <label key={d.code}>{d.name}
                    {d.value_type === 'ENUM' ? (
                      <Select style={{ width: '100%' }} allowClear value={profile.attributes?.[d.code] || undefined}
                              onChange={(v) => patch({ attributes: { ...profile.attributes, [d.code]: v } })}
                              options={(d.enum_options || []).map((o) => ({ value: o, label: o }))} />
                    ) : (
                      <Input value={profile.attributes?.[d.code] || ''}
                             onChange={(e) => patch({ attributes: { ...profile.attributes, [d.code]: e.target.value } })} />
                    )}
                  </label>
                ))}
              </div>
            )},
            { key: 'knowledge', label: '知识描述', children: (
              <div>
                <label>文档摘要
                  <Input.TextArea rows={4} value={profile.summary || ''} onChange={(e) => patch({ summary: e.target.value })} />
                </label>
                <label style={{ marginTop: 8 }}>业务关键词（Enter 添加）
                  <KwInput kws={profile.keywords || []} onAdd={(t) => patch({ keywords: [...(profile.keywords || []), { text: t, source: 'MANUAL', review_status: 'CONFIRMED' }] })}
                           onRemove={(i) => patch({ keywords: (profile.keywords || []).filter((_, j) => j !== i) })} />
                </label>
                <label style={{ marginTop: 8 }}>关联实体
                  <Select style={{ width: '100%' }} placeholder="＋ 从实体库选择" value={undefined}
                          onChange={(id) => {
                            const ent = entities.find((x) => x.id === id)
                            if (ent && !(profile.entities || []).some((x) => x.name === ent.standard_name)) {
                              patch({ entities: [...(profile.entities || []), { name: ent.standard_name, aliases: ent.aliases.map((a) => a.alias) }] })
                            }
                          }}
                          options={entities.filter((e) => e.enabled).map((e) => ({ value: e.id, label: e.standard_name }))} />
                  <div style={{ marginTop: 6 }}>
                    {(profile.entities || []).map((ent, i) => (
                      <Tag key={i} closable onClose={() => patch({ entities: (profile.entities || []).filter((_, j) => j !== i) })}>
                        {ent.name}{(ent.aliases || []).length ? ` (${ent.aliases.join('/')})` : ''}
                      </Tag>
                    ))}
                  </div>
                </label>
              </div>
            )},
            { key: 'questions', label: `典型问题 (${questions.length})`, children: (
              <div>
                {questions.map((q) => (
                  <div key={q.id} className="q-row">
                    <span>{q.question}</span>
                    <Tag style={{ fontSize: 11 }} color={q.source === 'AI' ? 'blue' : 'default'}>{q.source}</Tag>
                    <Tag style={{ fontSize: 11 }} color={q.review_status === 'CONFIRMED' ? 'success' : 'warning'}>{q.review_status}</Tag>
                    <Button size="small" type="text" onClick={async () => { await di.deleteQuestion(q.id); qc.invalidateQueries({ queryKey: ['di-questions', documentId] }) }}>✕</Button>
                  </div>
                ))}
                <QAdd docId={documentId} onDone={() => qc.invalidateQueries({ queryKey: ['di-questions', documentId] })} />
              </div>
            )},
            { key: 'versions', label: `版本历史 (${versions.length})`, children: (
              <div>
                {versions.map((v) => (
                  <div key={v.version_id} className="q-row">
                    <span>v{v.version_no}</span>
                    <Tag style={{ fontSize: 11 }} color={v.status === 'ROLLED_BACK' ? 'default' : 'success'}>{v.status}</Tag>
                    <span className="muted tiny">{v.change_note}</span>
                    <Button size="small" onClick={async () => {
                      await di.rollback(documentId, v.version_no)
                      toast.success(`已回滚到 v${v.version_no}（生成新版本）`)
                      qc.invalidateQueries({ queryKey: ['di-versions', documentId] })
                    }}>回滚到此版</Button>
                  </div>
                ))}
                {!versions.length && <span className="muted">尚无版本（发布后生成）</span>}
              </div>
            )},
          ]} />
          {suggestion && <AiDiffSuggestion profile={profile} patch={patch} sug={suggestion} onClose={() => setSuggestion(null)} />}
        </div>
      </div>
    </div>
  )
}

function KwInput({ kws, onAdd, onRemove }) {
  const [v, setV] = useState('')
  return (
    <>
      <Input value={v} onChange={(e) => setV(e.target.value)} onPressEnter={() => {
        if (v.trim()) { onAdd(v.trim()); setV('') }
      }} placeholder="完整业务短语，如：慢查询阈值" />
      <div style={{ marginTop: 6 }}>
        {kws.map((k, i) => (
          <Tag key={i} closable onClose={() => onRemove(i)}>
            {typeof k === 'string' ? k : k.text}{typeof k !== 'string' && k.source === 'AI' ? ' ⚡' : ''}
          </Tag>
        ))}
      </div>
    </>
  )
}

function QAdd({ docId, onDone }) {
  const [v, setV] = useState('')
  return (
    <Space.Compact style={{ width: '100%', marginTop: 8 }}>
      <Input value={v} onChange={(e) => setV(e.target.value)} placeholder="新增典型问题（用于文档定位，不作为证据）"
             onPressEnter={async () => { if (v.trim()) { await di.createQuestion(docId, { document_id: docId, question: v.trim(), source: 'MANUAL', review_status: 'CONFIRMED' }); setV(''); onDone() } }} />
      <Button onClick={async () => { if (v.trim()) { await di.createQuestion(docId, { document_id: docId, question: v.trim(), source: 'MANUAL', review_status: 'CONFIRMED' }); setV(''); onDone() } }}>添加</Button>
    </Space.Compact>
  )
}

/** AI 建议差异对比（11.6）：单项采纳/全部采纳/忽略，默认不覆盖人工内容 */
function AiDiffSuggestion({ profile, patch, sug, onClose }) {
  const curKws = (profile.keywords || []).map((k) => (typeof k === 'string' ? k : k.text))
  const newKws = sug.keywords || []
  const addedKws = newKws.filter((k) => !curKws.includes(k))
  const [picked, setPicked] = useState({})

  function adoptAll() {
    const changes = { summary: sug.summary || profile.summary, keywords: [...curKws, ...addedKws].map((t) => ({ text: t, source: curKws.includes(t) ? 'MANUAL' : 'AI', review_status: 'PENDING' })) }
    if (sug.suggested_entities?.length) changes.entities = profile.entities?.length ? profile.entities : sug.suggested_entities.map((n) => ({ name: n, aliases: [] }))
    if ((sug.suggested_tags || []).length && !(profile.tags || []).length) changes.tags = sug.suggested_tags
    patch(changes)
    onClose()
  }
  function adoptPicked() {
    const pickedKws = addedKws.filter((k) => picked[k])
    patch({ keywords: [...curKws, ...pickedKws].map((t) => ({ text: t, source: curKws.includes(t) ? 'MANUAL' : 'AI', review_status: 'PENDING' })) })
    onClose()
  }

  return (
    <div className="ai-diff">
      <div className="ai-diff-head"><b>✨ AI 建议（{sug.coverage}）</b><Button size="small" onClick={onClose}>忽略</Button></div>
      {sug.warnings?.length > 0 && <div className="rag-warning">⚠️ {sug.warnings.join('；')}</div>}
      <div className="diff-pair"><span className="muted tiny">当前摘要</span><div className="diff-old">{profile.summary || '（空）'}</div></div>
      <div className="diff-pair"><span className="muted tiny">建议摘要</span><div className="diff-new">{sug.summary}</div></div>
      <div className="diff-pair"><span className="muted tiny">建议新增关键词（点选采纳）</span>
        <div>{addedKws.length ? addedKws.map((k) => (
          <Tag.CheckableTag key={k} checked={!!picked[k]} onChange={(c) => setPicked((p) => ({ ...p, [k]: c }))}>{k}</Tag.CheckableTag>
        )) : <span className="muted tiny">无新增</span>}</div>
      </div>
      {(sug.example_questions || []).length > 0 && (
        <div className="diff-pair"><span className="muted tiny">建议典型问题</span>
          <div>{sug.example_questions.map((q) => <Tag key={q}>{q}</Tag>)}</div>
        </div>
      )}
      <Space style={{ marginTop: 8 }}>
        <Button size="small" onClick={adoptPicked} disabled={!Object.values(picked).some(Boolean)}>采纳选中</Button>
        <Button size="small" type="primary" onClick={adoptAll}>全部采纳（仅空缺项覆盖人工）</Button>
      </Space>
    </div>
  )
}
