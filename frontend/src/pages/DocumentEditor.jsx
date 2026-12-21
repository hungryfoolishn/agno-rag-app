import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { di } from '../services/di.js'
import { Field, Loading, Modal, StatusTag, Table, useToast } from '../components/ui.jsx'

const TABS = ['基础信息', '知识描述', '章节结构', '典型问题', '检索验证', '版本历史']

export default function DocumentEditor() {
  const { docId } = useParams()
  const toast = useToast()
  const [tab, setTab] = useState(0)
  const [profile, setProfile] = useState(null)
  const [sections, setSections] = useState(null)
  const [questions, setQuestions] = useState([])
  const [versions, setVersions] = useState([])
  const [templates, setTemplates] = useState([])
  const [categories, setCategories] = useState([])
  const [entities, setEntities] = useState([])
  const [preview, setPreview] = useState(null)
  const [saving, setSaving] = useState(false)
  const [enriching, setEnriching] = useState(false)
  const [suggestion, setSuggestion] = useState(null)
  const dirtyRef = useRef(false)
  const [dirty, setDirty] = useState(false)

  async function loadAll() {
    const p = await di.profile(docId)
    setProfile(p)
    const [secs, qs, vers, tpls, cats, ents] = await Promise.all([
      di.sections(docId).catch(() => ({ structure_available: false, sections: [] })),
      di.questions(docId).catch(() => []),
      di.versions(docId).catch(() => []),
      di.attrTemplates(),
      di.categories(),
      di.entities(),
    ])
    setSections(secs); setQuestions(qs); setVersions(vers)
    setTemplates(tpls); setCategories(cats); setEntities(ents)
  }

  useEffect(() => { loadAll().catch((e) => toast(e.message, 'error')) }, [docId])
  useEffect(() => {
    const h = (e) => { if (dirtyRef.current) { e.preventDefault(); e.returnValue = '' } }
    window.addEventListener('beforeunload', h)
    return () => window.removeEventListener('beforeunload', h)
  }, [])

  function patch(changes) {
    setProfile((p) => ({ ...p, ...changes }))
    dirtyRef.current = true
    setDirty(true)
  }

  async function save() {
    setSaving(true)
    try {
      const payload = {
        document_id: docId,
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
      const r = await di.saveProfile(docId, payload, profile.base_updated_at)
      setProfile((p) => ({ ...p, base_updated_at: r.base_updated_at }))
      dirtyRef.current = false; setDirty(false)
      toast('草稿已保存', 'success')
      loadAll().catch(() => {})
    } catch (e) {
      if (String(e.message).includes('CONFLICT')) {
        toast('配置已被他人修改，请刷新页面后重试', 'error')
      } else {
        toast('保存失败: ' + e.message, 'error')
      }
    } finally {
      setSaving(false)
    }
  }

  async function doPublish() {
    if (!profile.summary || (profile.keywords || []).length === 0) {
      toast('发布前需要：摘要 + 至少 1 个关键词', 'error')
      return
    }
    if (dirtyRef.current) { toast('请先保存草稿再发布', 'info'); return }
    try {
      const r = await di.publish(docId, profile.base_updated_at)
      toast(`已发布 v${r.version_no}，索引更新中`, 'success')
      loadAll().catch(() => {})
    } catch (e) {
      toast('发布失败: ' + e.message, 'error')
    }
  }

  async function doEnrich() {
    setEnriching(true)
    try {
      await di.refreshSections(docId).catch(() => {})
      const sug = await di.enrich(docId)
      setSuggestion(sug)
      if (sug.warnings?.length) toast(sug.warnings[0], 'info')
    } catch (e) {
      toast('AI 生成失败: ' + e.message, 'error')
    } finally {
      setEnriching(false)
    }
  }

  function adoptSuggestion(all = false) {
    if (!suggestion) return
    const changes = {}
    if (all || !profile.summary) changes.summary = suggestion.summary
    const newKws = suggestion.keywords || []
    const curKws = (profile.keywords || []).map((k) => k.text || k)
    const mergedKws = [...curKws]
    const add = all ? newKws : newKws.filter((k) => !curKws.includes(k))
    for (const k of add) if (!mergedKws.includes(k)) mergedKws.push(k)
    changes.keywords = mergedKws.map((t) => ({ text: t, source: curKws.includes(t) ? 'MANUAL' : 'AI', review_status: 'PENDING' }))
    if (all || !(profile.tags || []).length) changes.tags = suggestion.suggested_tags || []
    if (suggestion.suggested_entities?.length && (all || !(profile.entities || []).length)) {
      changes.entities = suggestion.suggested_entities.map((n) => ({ name: n, aliases: [], source: 'AI' }))
    }
    patch(changes)
    setSuggestion(null)
    toast('已采纳 AI 建议（草稿状态，请检查后保存发布）', 'success')
  }

  if (!profile) return <Loading />

  const template = templates.find((t) => t.name === '设备产品模板') // 简化：属性编辑用第一个模板定义

  return (
    <div className="di-page">
      <div className="di-page-head">
        <div>
          <Link to="/di/assets" className="breadcrumb">知识资产</Link> <span className="muted">/</span> <b>{profile.title}</b>
        </div>
        <div className="actions">
          <span className="muted">{dirty ? '● 有未保存修改' : ''}</span>
          <StatusTag status={profile.status || 'NOT_CREATED'} />
          {profile.source_status && profile.source_status !== 'OK' && <StatusTag status={profile.source_status} />}
          {profile.version_no ? <span className="muted">v{profile.version_no}</span> : null}
          <button className="btn ghost" onClick={doEnrich} disabled={enriching}>
            {enriching ? 'AI 生成中…' : '✨ AI 生成描述'}
          </button>
          <button className="btn ghost" onClick={save} disabled={saving}>{saving ? '保存中…' : '💾 保存草稿'}</button>
          <button className="btn primary" onClick={doPublish}>🚀 发布</button>
        </div>
      </div>

      <div className="di-tabs">
        {TABS.map((t, i) => (
          <button key={t} className={'di-tab' + (tab === i ? ' active' : '')} onClick={() => setTab(i)}>{t}</button>
        ))}
      </div>

      {tab === 0 && <TabBasic profile={profile} patch={patch} categories={categories} entities={entities} template={template} />}
      {tab === 1 && <TabKnowledge profile={profile} patch={patch} suggestion={suggestion} adopt={adoptSuggestion} />}
      {tab === 2 && <TabSections sections={sections} docId={docId} reload={loadAll} toast={toast} />}
      {tab === 3 && <TabQuestions questions={questions} docId={docId} reload={loadAll} toast={toast} profile={profile} patch={patch} />}
      {tab === 4 && <TabVerify docId={docId} profile={profile} />}
      {tab === 5 && <TabVersions versions={versions} docId={docId} reload={loadAll} toast={toast} />}
    </div>
  )
}

// ---------- Tab 1 基础信息 ----------
function TabBasic({ profile, patch, categories, entities, template }) {
  const attrDefs = template?.definitions || []
  return (
    <div className="di-card">
      <div className="form-grid">
        <Field label="原始文档名称"><input value={profile.title || ''} disabled /></Field>
        <Field label="所属知识库"><input value={profile.source?.knowledge_base_id?.slice(0, 8) + '…' || ''} disabled /></Field>
        <Field label="业务分类">
          <select value={profile.category_id || ''} onChange={(e) => patch({ category_id: e.target.value || null })}>
            <option value="">（未设置）</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.path.replace(/^\/|\/$/g, '') || c.name}</option>)}
          </select>
        </Field>
        <Field label="文档类型"><input value={profile.document_type || ''} onChange={(e) => patch({ document_type: e.target.value })} placeholder="如：运维手册 / 产品规格" /></Field>
        <Field label="标签（逗号分隔）">
          <input value={(profile.tags || []).join(', ')} onChange={(e) => patch({ tags: e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean) })} />
        </Field>
        <Field label="关联实体">
          <select value="" onChange={(e) => {
            const ent = entities.find((x) => x.id === e.target.value)
            if (!ent) return
            const cur = profile.entities || []
            if (cur.some((x) => x.name === ent.standard_name)) return
            patch({ entities: [...cur, { name: ent.standard_name, aliases: ent.aliases.map((a) => a.alias) }] })
          }}>
            <option value="">＋ 从实体库选择…</option>
            {entities.filter((e) => e.enabled).map((e) => <option key={e.id} value={e.id}>{e.standard_name}</option>)}
          </select>
        </Field>
      </div>
      <div className="entity-list">
        {(profile.entities || []).map((ent, i) => (
          <div key={i} className="entity-chip">
            <b>{ent.name}</b>
            <span className="muted">{(ent.aliases || []).join(' / ') || '无别名'}</span>
            <button className="chip-x" onClick={() => patch({ entities: profile.entities.filter((_, j) => j !== i) })}>✕</button>
          </div>
        ))}
        {!(profile.entities || []).length && <span className="muted">尚未关联实体（可在「业务实体」页创建）</span>}
      </div>
      <h4>动态属性</h4>
      <div className="form-grid">
        {attrDefs.map((d) => (
          <Field key={d.code} label={d.name + (d.required ? ' *' : '')}>
            {d.value_type === 'ENUM' ? (
              <select value={profile.attributes?.[d.code] || ''} onChange={(e) => patch({ attributes: { ...profile.attributes, [d.code]: e.target.value } })}>
                <option value="">（未设置）</option>
                {d.enum_options.map((o) => <option key={o} value={o}>{o}</option>)}
              </select>
            ) : (
              <input value={profile.attributes?.[d.code] || ''} onChange={(e) => patch({ attributes: { ...profile.attributes, [d.code]: e.target.value } })} />
            )}
          </Field>
        ))}
        {!attrDefs.length && <span className="muted">属性模板为空（可在「属性模板」页维护）</span>}
      </div>
      <h4>原文信息</h4>
      <div className="muted small">
        解析: <StatusTag status={profile.source?.parse_status} />　启用: <StatusTag status={profile.source?.enable_status} />
        　revision: <code>{profile.source?.source_revision}</code>
      </div>
    </div>
  )
}

// ---------- Tab 2 知识描述 ----------
function TabKnowledge({ profile, patch, suggestion, adopt }) {
  const [kwInput, setKwInput] = useState('')
  const kws = profile.keywords || []
  return (
    <div className="di-card">
      <Field label="文档摘要">
        <textarea rows={4} value={profile.summary || ''} onChange={(e) => patch({ summary: e.target.value })}
                  placeholder="80-200 字的文档业务摘要" />
      </Field>
      <Field label="业务关键词（Enter 添加）">
        <input value={kwInput} onChange={(e) => setKwInput(e.target.value)}
               onKeyDown={(e) => {
                 if (e.key === 'Enter' && kwInput.trim()) {
                   patch({ keywords: [...kws, { text: kwInput.trim(), source: 'MANUAL', review_status: 'CONFIRMED', weight: 0.5 }] })
                   setKwInput('')
                 }
               }}
               placeholder="完整业务短语，如：慢查询阈值 / 非自愿退票" />
      </Field>
      <div className="kw-list">
        {kws.map((k, i) => (
          <span key={i} className={'kw-chip' + (k.review_status === 'PENDING' ? ' pending' : '')}>
            {k.text}
            <small>{k.source === 'AI' ? ' AI' : ''}{k.is_core ? ' ★' : ''}</small>
            <button className="chip-x" onClick={() => patch({ keywords: kws.filter((_, j) => j !== i) })}>✕</button>
          </span>
        ))}
        {!kws.length && <span className="muted">还没有关键词，AI 生成或手工添加</span>}
      </div>
      {suggestion && (
        <div className="suggestion-box">
          <h4>✨ AI 建议（{suggestion.coverage}）</h4>
          {suggestion.warnings?.length > 0 && <div className="rag-warning">⚠️ {suggestion.warnings.join('；')}</div>}
          <p><b>摘要：</b>{suggestion.summary}</p>
          <p><b>关键词：</b>{(suggestion.keywords || []).join('、')}</p>
          <p><b>典型问题：</b>{(suggestion.example_questions || []).join('；')}</p>
          <div className="actions">
            <button className="btn ghost" onClick={() => setSuggestion(null)}>忽略</button>
            <button className="btn" onClick={() => adopt(false)}>采纳空缺项</button>
            <button className="btn primary" onClick={() => adopt(true)}>全部采纳</button>
          </div>
        </div>
      )}
    </div>
  )
}

// ---------- Tab 3 章节结构 ----------
function TabSections({ sections, docId, reload, toast }) {
  const [selected, setSelected] = useState(null)
  return (
    <div className="di-card two-col">
      <div>
        <div className="actions" style={{ marginBottom: 8 }}>
          <button className="btn ghost" onClick={async () => {
            const r = await di.refreshSections(docId)
            toast(r.structure_available ? `章节树已重建（${r.section_count} 节）` : '该文档无可识别的标题结构', r.structure_available ? 'success' : 'info')
            reload()
          }}>🔄 重建章节树</button>
          {!sections?.structure_available && sections?.sections?.length === 0 && (
            <span className="muted">结构不可用：文档级检索仍可正常使用</span>
          )}
        </div>
        <ul className="section-tree">
          {(sections?.sections || []).map((s) => (
            <li key={s.section_id} style={{ paddingLeft: (s.heading_level - 1) * 16 }}
                className={selected?.section_id === s.section_id ? 'active' : ''}
                onClick={() => setSelected(s)}>
              {s.title}
            </li>
          ))}
        </ul>
      </div>
      <div className="section-detail">
        {selected ? (
          <>
            <h4>{selected.section_path}</h4>
            <p className="muted small">来源 Chunk: <code>{selected.source_anchor}</code></p>
            <pre className="preview">{selected.content_head || '（无内容预览）'}</pre>
          </>
        ) : <span className="muted">点击左侧章节查看详情</span>}
      </div>
    </div>
  )
}

// ---------- Tab 4 典型问题 ----------
function TabQuestions({ questions, docId, reload, toast, profile, patch }) {
  const [text, setText] = useState('')
  const [aiLoading, setAiLoading] = useState(false)
  async function add() {
    if (!text.trim()) return
    await di.createQuestion(docId, { document_id: docId, question: text.trim(), source: 'MANUAL', review_status: 'CONFIRMED' })
    setText(''); reload(); toast('已添加', 'success')
  }
  async function aiRecommend() {
    setAiLoading(true)
    try {
      // 用 AI 富化的典型问题（不落库，逐条采纳）
      const sug = await di.enrich(docId)
      const cur = (profile.example_question_ids || [])
      for (const q of (sug.example_questions || []).slice(0, 5)) {
        await di.createQuestion(docId, { document_id: docId, question: q, source: 'AI', review_status: 'PENDING' })
      }
      toast(`AI 推荐 ${Math.min(5, sug.example_questions?.length || 0)} 条（PENDING，请审核）`, 'success')
      reload()
    } catch (e) {
      toast('AI 推荐失败: ' + e.message, 'error')
    } finally {
      setAiLoading(false)
    }
  }
  const pending = questions.filter((q) => q.review_status === 'PENDING')
  return (
    <div className="di-card">
      <div className="actions" style={{ marginBottom: 8 }}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="新增典型问题…" style={{ flex: 1 }}
               onKeyDown={(e) => e.key === 'Enter' && add()} />
        <button className="btn" onClick={add}>＋ 添加</button>
        <button className="btn ghost" onClick={aiRecommend} disabled={aiLoading}>
          {aiLoading ? '生成中…' : '✨ AI 推荐'}</button>
        {pending.length > 0 && (
          <button className="btn ghost" onClick={async () => {
            await di.batchEnableQuestions(pending.map((q) => q.id), true)
            toast(`已批量确认 ${pending.length} 条`, 'success'); reload()
          }}>✅ 批量确认 {pending.length} 条</button>
        )}
      </div>
      <Table rowKey="id" rows={questions} empty="暂无典型问题。典型问题只用于文档定位，不作为最终证据。"
        columns={[
          { key: 'question', title: '问题' },
          { key: 'source', title: '来源', width: 80, render: (q) => q.source === 'AI' ? 'AI' : '人工' },
          { key: 'status', title: '状态', width: 110, render: (q) => <StatusTag status={q.review_status} /> },
          { key: 'enabled', title: '启用', width: 80, render: (q) => (
            <input type="checkbox" checked={q.enabled} onChange={async (e) => {
              await di.updateQuestion(q.id, { ...q, enabled: e.target.checked }); reload()
            }} />) },
          { key: 'op', title: '', width: 60, render: (q) => (
            <button className="chip-x" onClick={async () => { await di.deleteQuestion(q.id); reload() }}>✕</button>) },
        ]} />
    </div>
  )
}

// ---------- Tab 5 检索验证 ----------
function TabVerify({ docId, profile }) {
  const [query, setQuery] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  async function run() {
    if (!query.trim()) return
    setLoading(true)
    try {
      // 限定当前文档检索（knowledge_ids=[本文档]）
      const r = await di.search({
        query, mode: 'profile_scoped', document_ids: [docId], top_k: 5,
      })
      setResult(r)
    } catch (e) {
      toast('检索失败: ' + e.message, 'error')
    } finally {
      setLoading(false)
    }
  }
  const hit = result?.plan?.candidates?.some((c) => c.knowledge_id === profile.source?.knowledge_id)
  return (
    <div className="di-card">
      <div className="actions" style={{ marginBottom: 10 }}>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="输入用户自然语言问题，验证本文档是否被命中…" style={{ flex: 1 }}
               onKeyDown={(e) => e.key === 'Enter' && run()} />
        <button className="btn primary" onClick={run} disabled={loading}>{loading ? '检索中…' : '🔍 检索'}</button>
      </div>
      {result && (
        <>
          <p>
            {hit ? '✅ 本文档被命中' : '❌ 本文档未被命中'}　状态: <StatusTag status={result.status} />
            　模式: {result.plan?.effective_mode}
          </p>
          <h4>文档级候选</h4>
          <Table rowKey={(c) => c.knowledge_id} rows={result.plan?.candidates || []} empty="无候选"
            columns={[
              { key: 'rank', title: '#', width: 40 },
              { key: 'title', title: '文档' },
              { key: 'score', title: '得分', width: 80, render: (c) => c.score.toFixed(4) },
              { key: 'reasons', title: '命中原因', render: (c) => (c.reasons || []).join('；') || '—' },
            ]} />
          <h4>正文证据</h4>
          {result.evidences?.length === 0 && <span className="muted">无正文证据</span>}
          {(result.evidences || []).map((ev) => (
            <div key={ev.chunk_id} className="evidence-card">
              <div className="evidence-head">[{ev.citation_no}] {ev.knowledge_title} · score {ev.score?.toFixed(3)} · <code>{ev.chunk_id.slice(0, 8)}…</code></div>
              <pre className="preview">{ev.content}</pre>
            </div>
          ))}
        </>
      )}
      {!result && <Empty text="输入问题后执行检索，查看本文档的命中情况" />}
    </div>
  )
}

// ---------- Tab 6 版本历史 ----------
function TabVersions({ versions, docId, reload, toast }) {
  const [diff, setDiff] = useState(null)
  const [v1, setV1] = useState('')
  const [v2, setV2] = useState('')
  return (
    <div className="di-card">
      <Table rowKey="version_id" rows={versions} empty="尚无版本历史（发布后生成）"
        columns={[
          { key: 'version_no', title: '版本', width: 80, render: (v) => `v${v.version_no}` },
          { key: 'status', title: '状态', width: 120, render: (v) => <StatusTag status={v.status} /> },
          { key: 'change_note', title: '说明' },
          { key: 'created_by', title: '操作来源', width: 100 },
          { key: 'created_at', title: '时间', width: 180 },
          { key: 'op', title: '', width: 140, render: (v) => (
            <span className="actions">
              <button className="btn ghost small" onClick={async () => {
                await di.rollback(docId, v.version_no)
                toast(`已回滚到 v${v.version_no}（生成新版本）`, 'success'); reload()
              }}>回滚到此版</button>
            </span>) },
        ]} />
      <h4>版本差异对比</h4>
      <div className="actions">
        <select value={v1} onChange={(e) => setV1(e.target.value)}>
          <option value="">版本A</option>
          {versions.map((v) => <option key={v.version_id} value={v.version_no}>v{v.version_no}</option>)}
        </select>
        <select value={v2} onChange={(e) => setV2(e.target.value)}>
          <option value="">版本B</option>
          {versions.map((v) => <option key={v.version_id} value={v.version_no}>v{v.version_no}</option>)}
        </select>
        <button className="btn ghost" disabled={!v1 || !v2} onClick={async () => {
          const d = await di.versionDiff(docId, Number(v1), Number(v2))
          setDiff(d)
        }}>对比</button>
      </div>
      {diff && (
        <div className="diff-box">
          {Object.keys(diff.diff).length === 0 && <span className="muted">两个版本无差异</span>}
          {Object.entries(diff.diff).map(([k, v]) => (
            <div key={k}>
              <b>{k}</b>：
              {v.v1 !== undefined ? <span className="muted">「{JSON.stringify(v.v1)}」→「{JSON.stringify(v.v2)}」</span>
                : <span>新增 <code>{JSON.stringify(v.added)}</code>；移除 <code>{JSON.stringify(v.removed)}</code></span>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
