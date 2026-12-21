"""文档级召回通道（A 实体 / B 关键词 / C 摘要 / D 典型问题）+ 加权 RRF 融合。"""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import config as dcfg
from ..contracts import DocumentCandidate, QueryAnalysis
from ..models import DiDocument, DiProfile, DiScopeIndex

logger = logging.getLogger(__name__)


async def load_profiles(s: Session, kb_ids: list[str], document_ids: list[str] | None,
                        draft_preview: bool = False) -> list[dict]:
    """授权范围内已发布 Profile（published_payload；草稿/停用/缺失不参与）。

    draft_preview=True 时使用草稿 payload（仅限验证 Lab 预览，正式检索禁止）。"""
    rows = s.execute(select(DiProfile, DiDocument).join(
        DiDocument, DiDocument.id == DiProfile.document_id)).all()
    out = []
    for prof, doc in rows:
        if draft_preview:
            if prof.payload is None:
                continue
            body = prof.payload
        else:
            if prof.status != "PUBLISHED" or prof.published_payload is None:
                continue
            body = prof.published_payload
        if doc.knowledge_base_id not in kb_ids or doc.enable_status == "disabled":
            continue
        if doc.missing_since:
            continue
        if document_ids is not None and doc.id not in document_ids:
            continue
        out.append({"document_id": doc.id, "knowledge_id": doc.knowledge_id,
                    "kb_id": doc.knowledge_base_id, "title": doc.title,
                    "payload": body})
    return out


async def channel_entity(s: Session, analysis: QueryAnalysis, kb_ids: list[str],
                         document_ids: list[str] | None,
                         draft_preview: bool = False) -> dict[str, DocumentCandidate]:
    """A：实体标准名/别名命中（实体库内匹配 + Profile 关联）。"""
    out: dict[str, DocumentCandidate] = {}
    if not analysis.entities and not analysis.aliases:
        return out
    profiles = await load_profiles(s, kb_ids, document_ids, draft_preview)
    for p in profiles:
        payload = p["payload"]
        hits_ent = [e for e in (analysis.entities or [])
                    if any(e.casefold() == str(ent.get("name", "")).casefold()
                           for ent in (payload.get("entities") or []))]
        hit_alias = []
        prof_aliases = {str(x).casefold()
                        for ent in (payload.get("entities") or [])
                        for x in (ent.get("aliases") or [])}
        for a in (analysis.aliases or []):
            if a.casefold() in prof_aliases:
                hit_alias.append(a)
        if not hits_ent and not hit_alias:
            continue
        cand = out.setdefault(p["document_id"], DocumentCandidate(
            knowledge_id=p["knowledge_id"], knowledge_base_id=p["kb_id"],
            title=p["title"], matched_entities=[], matched_aliases=[], reasons=[]))
        cand.matched_entities += [h for h in hits_ent if h not in cand.matched_entities]
        cand.matched_aliases += [h for h in hit_alias if h not in cand.matched_aliases]
        cand.reasons.append("实体命中: " + ",".join(hits_ent + hit_alias))
    return out


async def channel_keyword(s: Session, analysis: QueryAnalysis, kb_ids: list[str],
                          document_ids: list[str] | None,
                          draft_preview: bool = False) -> dict[str, DocumentCandidate]:
    """B：业务关键词命中（Profile 关键词列表）。"""
    out: dict[str, DocumentCandidate] = {}
    if not analysis.keywords:
        return out
    profiles = await load_profiles(s, kb_ids, document_ids, draft_preview)
    for p in profiles:
        payload = p["payload"]
        prof_kws = {str(kw.get("text", "")).casefold() for kw in (payload.get("keywords") or [])}
        hit = [k for k in analysis.keywords if k.casefold() in prof_kws]
        if not hit:
            continue
        cand = out.setdefault(p["document_id"], DocumentCandidate(
            knowledge_id=p["knowledge_id"], knowledge_base_id=p["kb_id"],
            title=p["title"], matched_keywords=[], reasons=[]))
        cand.matched_keywords += [h for h in hit if h not in cand.matched_keywords]
        cand.reasons.append("关键词命中: " + ",".join(hit))
    return out


def _as_list(vec):
    """pgvector Vector → list。"""
    if isinstance(vec, (list, tuple)):
        return list(vec)
    if hasattr(vec, "to_list"):
        return vec.to_list()
    if hasattr(vec, "tolist"):
        return vec.tolist()
    s = str(vec).strip("[]()")
    return [float(x) for x in s.split(",") if x.strip()]


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


async def channel_semantic(s: Session, kind: str, query_vec: list[float] | None,
                           kb_ids: list[str], document_ids: list[str] | None
                           ) -> tuple[dict[str, DocumentCandidate], str | None]:
    """C 摘要 / D 典型问题：pgvector 应用层精确余弦。不可用返回跳过原因。"""
    if query_vec is None:
        return {}, "embedding 不可用"
    rows = s.execute(select(DiScopeIndex).where(DiScopeIndex.kind == kind,
                                                DiScopeIndex.status == "READY")).scalars().all()
    if not rows:
        return {}, "索引为空"
    docs = {d.id: d for d in s.execute(select(DiDocument)).scalars().all()
            if d.knowledge_base_id in kb_ids and d.enable_status != "disabled" and not d.missing_since}
    scored: list[tuple[float, DiScopeIndex]] = []
    for r in rows:
        if r.embedding is None:
            continue
        emb = _as_list(r.embedding)
        if len(emb) != len(query_vec):
            continue
        doc = docs.get(r.document_id)
        if doc is None:
            continue
        if document_ids is not None and r.document_id not in document_ids:
            continue
        scored.append((cosine(query_vec, emb), r))
    scored.sort(key=lambda x: -x[0])
    out: dict[str, DocumentCandidate] = {}
    for sim, r in scored[:20]:
        doc = docs[r.document_id]
        cand = out.setdefault(r.document_id, DocumentCandidate(
            knowledge_id=doc.knowledge_id, knowledge_base_id=doc.knowledge_base_id,
            title=doc.title, reasons=[]))
        cand.score = sim
        if kind == "question":
            cand.matched_example_questions.append(r.text_used)
            cand.reasons.append(f"典型问题相似 {sim:.2f}: {r.text_used[:30]}")
        else:
            cand.reasons.append(f"摘要相似 {sim:.2f}")
    return out, None


def fuse(channels: dict[str, dict[str, DocumentCandidate]]) -> list[DocumentCandidate]:
    """加权 RRF：score = Σ w_c / (k + rank_c)，仅对命中通道求和。"""
    weights = dcfg.CHANNEL_WEIGHTS
    k = dcfg.RRF_K
    by_doc: dict[str, DocumentCandidate] = {}
    for name, cands in channels.items():
        ranked = sorted(cands.values(), key=lambda c: -c.score)
        for rank, cand in enumerate(ranked, start=1):
            key = cand.knowledge_base_id + ":" + (cand.knowledge_id or cand.title)
            if key not in by_doc:
                merged = cand.model_copy(deep=True)
                merged.channel_ranks = {}
                merged.score = 0.0
                by_doc[key] = merged
            target = by_doc[key]
            target.channel_ranks[name] = rank
            target.score += weights.get(name, 0.0) / (k + rank)
            if name == "summary" and rank == 1:
                target.reasons.append("摘要排名第一")
    out = sorted(by_doc.values(), key=lambda c: -c.score)
    for i, cand in enumerate(out, start=1):
        cand.rank = i
        cand.score = round(cand.score, 4)
    return out
