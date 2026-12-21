"""检索编排器：四种模式的统一入口 + 证据校验。

PROFILE_SCOPED 第二阶段用 WeKnora hybrid-search + knowledge_ids（Phase 0 已验证服务端强制）。
返回结果逐条校验归属请求范围，越界丢弃并记诊断——绝不静默扩大。
"""
import asyncio
import logging
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config as dcfg
from ..contracts import (DocumentCandidate, QueryAnalysis, RetrievalDiagnostics,
                         RetrievalEvidence, RetrievalMode, RetrievalPlan,
                         RetrievalResult, RetrievalStatus, ScopeType)
from ..indexing_service import is_index_ready
from app.weknora_client import WeKnoraClient, WeKnoraError
from .analyzer import analyze
from .channels import channel_entity, channel_keyword, channel_semantic, fuse, load_profiles
from .scope import resolve_scope

logger = logging.getLogger(__name__)


class RetrievalOrchestrator:
    def __init__(self, client: WeKnoraClient):
        self.client = client

    async def retrieve(self, s: Session, query: str,
                       requested_mode: RetrievalMode | None = None,
                       request_kb_ids: list[str] | None = None,
                       request_document_ids: list[str] | None = None,
                       cn_en: str = "CN",
                       top_k: int | None = None,
                       draft_preview: bool = False,
                       channels_filter: list[str] | None = None) -> RetrievalResult:
        t0 = time.time()
        mode = requested_mode or RetrievalMode(dcfg.DI_RETRIEVAL_MODE)
        retrieval_id = uuid.uuid4().hex[:16]
        scope = resolve_scope(s, request_kb_ids, request_document_ids, cn_en)
        diag = RetrievalDiagnostics(fusion_weights=dict(dcfg.CHANNEL_WEIGHTS))

        def finish(status: RetrievalStatus, plan=None, evidences=None) -> RetrievalResult:
            return RetrievalResult(
                plan=plan or RetrievalPlan(
                    retrieval_id=retrieval_id, query=query, requested_mode=mode,
                    effective_mode=mode, scope=scope,
                    analysis=QueryAnalysis(original_query=query),
                    candidates=[]),
                evidences=evidences or [], status=status,
                elapsed_ms={"doc_ms": int((time.time() - t0) * 1000), "content_ms": 0},
                diagnostics=diag)

        # 1. 范围
        if scope.scope_type in (ScopeType.UNCONFIGURED, ScopeType.INVALID_SCOPE):
            return finish(RetrievalStatus.SCOPE_DENIED)
        if scope.scope_type == ScopeType.EMPTY_SCOPE:
            return finish(RetrievalStatus.NO_DOCUMENT_MATCH)

        # NATIVE：直接正文检索（授权 KB 全库），保留原始基线
        if mode == RetrievalMode.NATIVE:
            return await self._native(s, query, scope, mode, retrieval_id, diag, top_k, t0)

        # 2. 查询理解
        analysis = analyze(s, query, cn_en)
        t_doc = time.time()

        # TAG_SCOPED：WeKnora mentioned_items 标签范围（不走 Profile）
        if mode == RetrievalMode.TAG_SCOPED:
            return await self._tag_scoped(s, query, scope, analysis, mode, retrieval_id, diag, top_k, t0)

        # 3. 文档级四通道
        diag.channels_used, candidates = [], []
        ch_a = await channel_entity(s, analysis, scope.kb_ids, scope.document_ids, draft_preview)
        ch_b = await channel_keyword(s, analysis, scope.kb_ids, scope.document_ids, draft_preview)
        diag.channels_used += [c for c, r in (("entity", ch_a), ("keyword", ch_b)) if r]
        query_vec = None
        try:
            from ..indexing_service import _embed
            query_vec = await asyncio.to_thread(_embed, query, s)
        except Exception as e:
            logger.warning("query embedding failed: %s", e)
        ch_c, skip_c = await channel_semantic(s, "summary", query_vec, scope.kb_ids, scope.document_ids)
        ch_d, skip_d = await channel_semantic(s, "question", query_vec, scope.kb_ids, scope.document_ids)
        if not is_index_ready(s):
            diag.channel_skipped["summary"] = diag.channel_skipped["question"] = "索引未就绪"
        else:
            if skip_c:
                diag.channel_skipped["summary"] = skip_c
            if skip_d:
                diag.channel_skipped["question"] = skip_d
            diag.channels_used += [n for n, r in (("summary", ch_c), ("example_question", ch_d)) if r and n not in diag.channel_skipped]
        channels = {k: v for k, v in (("entity", ch_a), ("keyword", ch_b),
                                      ("summary", ch_c), ("example_question", ch_d)) if v}
        if channels_filter:
            channels = {k: v for k, v in channels.items() if k in channels_filter}
            diag.channels_used = [c for c in diag.channels_used if c in channels_filter]
        candidates = fuse(channels)
        diag.doc_candidates_considered = len(candidates)
        doc_ms = int((time.time() - t_doc) * 1000)

        # 多实体歧义：≥2 个不同实体在实体通道命中且候选彼此无重叠时，提示澄清
        entity_hit_docs = [c for c in ch_a.values() if c.matched_entities]
        distinct_ents = {e for c in entity_hit_docs for e in c.matched_entities}
        ambiguous = sorted(distinct_ents) if len(distinct_ents) >= 2 else []

        plan = RetrievalPlan(
            retrieval_id=retrieval_id, query=query, requested_mode=mode,
            effective_mode=mode, scope=scope, analysis=analysis,
            candidates=candidates[: (top_k or dcfg.DI_TOP_K)],
            ambiguous_entities=ambiguous)

        # 无文档命中
        if not candidates:
            status = RetrievalStatus.NO_DOCUMENT_MATCH
            return RetrievalResult(plan=plan, evidences=[], status=status,
                                   elapsed_ms={"doc_ms": doc_ms, "content_ms": 0},
                                   diagnostics=diag)

        # 4. 第二阶段：真实文档范围正文检索
        selected = plan.candidates[: (top_k or dcfg.DI_TOP_K)]
        result = await self._content_search(s, query, selected, plan, diag, top_k, t0, doc_ms,
                                            allow_unscoped_supplement=(mode == RetrievalMode.PROFILE_AUGMENTED))
        if ambiguous and len(ambiguous) >= 2 and result.status == RetrievalStatus.SUCCESS:
            # 歧义时保留候选与证据供 Lab 查看，但明确标记需要澄清
            result.status = RetrievalStatus.NEED_CLARIFICATION
        return result

    # ---------- 模式实现 ----------

    async def _native(self, s, query, scope, mode, retrieval_id, diag, top_k, t0):
        analysis = analyze(s, query)
        plan = RetrievalPlan(retrieval_id=retrieval_id, query=query, requested_mode=mode,
                             effective_mode=mode, scope=scope, analysis=analysis)
        evidences, err = await self._safe_knowledge_search(query, scope, top_k or dcfg.DI_TOP_K, diag)
        if err:
            return RetrievalResult(plan=plan, evidences=[], status=RetrievalStatus.RETRIEVAL_ERROR,
                                   diagnostics=diag, elapsed_ms={"doc_ms": 0, "content_ms": 0})
        evidences = self._verify_evidences(evidences, scope, diag)
        if not evidences:
            status = RetrievalStatus.NO_CONTENT_MATCH
        else:
            status = RetrievalStatus.SUCCESS
        self._assign_citations(evidences)
        return RetrievalResult(plan=plan, evidences=evidences, status=status,
                               elapsed_ms={"doc_ms": 0,
                                           "content_ms": int((time.time() - t0) * 1000)},
                               diagnostics=diag)

    async def _tag_scoped(self, s, query, scope, analysis, mode, retrieval_id, diag, top_k, t0):
        plan = RetrievalPlan(retrieval_id=retrieval_id, query=query, requested_mode=mode,
                             effective_mode=mode, scope=scope, analysis=analysis)
        # 用分析出的实体/关键词名找 WeKnora 标签（同名优先），否则无标签回退全库
        tag_items = await self._resolve_weknora_tags(s, analysis, scope)
        if tag_items:
            plan.analysis.matched_tag_names = [t["name"] for t in tag_items]
        diag.weknora_calls.append({"api": "knowledge-search", "tag_scoped": bool(tag_items)})
        try:
            items = await self.client.search(query, kb_ids=scope.kb_ids,
                                             match_count=top_k or dcfg.DI_TOP_K,
                                             tags=tag_items or None)
        except (WeKnoraError, Exception) as e:
            logger.warning("tag_scoped search failed: %s", e)
            return RetrievalResult(plan=plan, evidences=[], status=RetrievalStatus.RETRIEVAL_ERROR,
                                   diagnostics=diag)
        evidences = [RetrievalEvidence(
            chunk_id=h.chunk_id or h.knowledge_id, knowledge_id=h.knowledge_id,
            knowledge_base_id=h.knowledge_base_id, knowledge_title=h.knowledge_title,
            content=h.content, score=h.score) for h in items]
        evidences = self._verify_evidences(evidences, scope, diag)
        self._assign_citations(evidences)
        status = RetrievalStatus.SUCCESS if evidences else RetrievalStatus.NO_CONTENT_MATCH
        return RetrievalResult(plan=plan, evidences=evidences, status=status,
                               elapsed_ms={"doc_ms": 0,
                                           "content_ms": int((time.time() - t0) * 1000)},
                               diagnostics=diag)

    async def _resolve_weknora_tags(self, s, analysis, scope) -> list[dict]:
        """把分析出的实体/关键词名映射为 WeKnora 标签 mentioned_items。"""
        if not (analysis.entities or analysis.keywords):
            return []
        names = set(analysis.entities) | set(analysis.keywords)
        items = []
        for kb in scope.kb_ids:
            try:
                tags = await self.client.list_tags(kb)
            except WeKnoraError:
                continue
            for t in tags:
                if t.get("name") in names:
                    items.append({"id": t["id"], "name": t["name"], "type": "tag", "kb_id": kb})
        return items

    async def _content_search(self, s, query, selected: list[DocumentCandidate],
                              plan, diag, top_k, t0, doc_ms, allow_unscoped_supplement=False):
        """按 KB 分组调用 hybrid-search + knowledge_ids；PROFILE_AUGMENTED 增加补充通道。"""
        t_c = time.time()
        by_kb: dict[str, list[str]] = {}
        for c in selected:
            by_kb.setdefault(c.knowledge_base_id, []).append(c.knowledge_id)

        evidences: list[RetrievalEvidence] = []
        total_budget = top_k or dcfg.DI_TOP_K
        per_kb = max(2, total_budget)
        for kb_id, kids in by_kb.items():
            diag.weknora_calls.append({"api": "hybrid-search", "kb_id": kb_id,
                                       "knowledge_ids": kids})
            try:
                raw = await self.client.hybrid_search(kb_id, query, knowledge_ids=kids,
                                                      match_count=per_kb)
            except WeKnoraError as e:
                logger.warning("hybrid-search failed: %s", e)
                diag.degraded_reason = f"hybrid-search failed: {e}"
                continue
            evidences.extend(RetrievalEvidence(
                chunk_id=h.get("id") or "", knowledge_id=h.get("knowledge_id") or "",
                knowledge_base_id=h.get("knowledge_base_id") or kb_id,
                knowledge_title=h.get("knowledge_title") or "",
                content=h.get("content") or "", score=float(h.get("score") or 0.0),
                match_type=h.get("match_type")) for h in raw)

        allowed_docs = set(plan.scope.document_ids) if plan.scope.document_ids is not None else None
        if allow_unscoped_supplement and plan.requested_mode == RetrievalMode.PROFILE_AUGMENTED:
            # 补充通道：授权范围直接正文检索（不扩大 KB/租户/领域）
            sup, err = await self._safe_knowledge_search(query, plan.scope, per_kb, diag)
            if not err:
                evidences.extend(sup)

        evidences = self._verify_evidences(evidences, plan.scope, diag, selected_docs=allowed_docs)
        # 按分数排序去重（同一 chunk 去重）
        seen = set()
        uniq = []
        for ev in sorted(evidences, key=lambda e: -e.score):
            if ev.chunk_id in seen:
                continue
            seen.add(ev.chunk_id)
            uniq.append(ev)
        evidences = uniq[: (top_k or dcfg.DI_TOP_K) * 2]

        self._assign_citations(evidences)
        content_ms = int((time.time() - t_c) * 1000)
        if not evidences:
            status = RetrievalStatus.NO_CONTENT_MATCH
        else:
            status = RetrievalStatus.SUCCESS
        return RetrievalResult(plan=plan, evidences=evidences, status=status,
                               elapsed_ms={"doc_ms": doc_ms, "content_ms": content_ms},
                               diagnostics=diag)

    async def _safe_knowledge_search(self, query, scope, top_k, diag):
        try:
            hits = await self.client.search(query, kb_ids=scope.kb_ids, match_count=top_k)
            diag.weknora_calls.append({"api": "knowledge-search", "kb_ids": scope.kb_ids})
            return [RetrievalEvidence(
                chunk_id=h.chunk_id or h.knowledge_id, knowledge_id=h.knowledge_id,
                knowledge_base_id=h.knowledge_base_id, knowledge_title=h.knowledge_title,
                content=h.content, score=h.score) for h in hits], None
        except WeKnoraError as e:
            logger.warning("knowledge-search failed: %s", e)
            diag.degraded_reason = str(e)
            return [], e

    # ---------- 证据校验与引用编号 ----------

    def _verify_evidences(self, evidences, scope, diag, selected_docs: set | None = None) -> list:
        """校验每条证据归属：KB ∈ 授权、文档 ∈ 范围/选定集合。越界丢弃并计数。"""
        allowed_kbs = set(scope.kb_ids)
        dropped = 0
        out = []
        from ..models import DiDocument
        from ..database import get_session
        s = get_session()
        try:
            doc_map = {d.knowledge_id: d for d in s.execute(select(DiDocument)).scalars().all()
                       if d.knowledge_id in {e.knowledge_id for e in evidences}}
        finally:
            s.close()
        for ev in evidences:
            if ev.knowledge_base_id not in allowed_kbs:
                dropped += 1
                continue
            doc = doc_map.get(ev.knowledge_id)
            if doc is None:
                dropped += 1
                continue
            if doc.enable_status == "disabled" or doc.missing_since:
                dropped += 1  # 停用/已删除文档不得成为证据
                continue
            if selected_docs is not None and doc.id not in selected_docs:
                dropped += 1
                continue
            out.append(ev)
        diag.scope_violation_dropped = dropped
        if dropped:
            diag.weknora_calls.append({"violation_dropped": dropped})
        return out

    @staticmethod
    def _assign_citations(evidences: list[RetrievalEvidence]):
        """单次检索内引用编号全局一致（按文档分组连续编号，重复 chunk 已去重）。"""
        no = 0
        last_kid = None
        for ev in evidences:
            if ev.knowledge_id != last_kid:
                no += 1
                last_kid = ev.knowledge_id
            ev.citation_no = no
