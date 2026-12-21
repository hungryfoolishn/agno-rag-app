"""增量语义索引：仅对已发布 Profile 的摘要与典型问题向量化（pgvector）。

- 不重算正文 embedding，不动 WeKnora 索引
- 发布/回滚/停用后置 STALE，由 build_pending 增量重建
- embedding 维度启动实测（不写死）
"""
import logging
import os
from datetime import datetime, timezone

import requests as _requests
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import config
from .models import DiExampleQuestion, DiProfile, DiScopeIndex

logger = logging.getLogger(__name__)

_DIM_CACHE: int | None = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def embedding_dim(session: Session) -> int | None:
    global _DIM_CACHE
    if _DIM_CACHE:
        return _DIM_CACHE
    try:
        vec = _embed("dim probe", session)
        if vec:
            _DIM_CACHE = len(vec)
            return _DIM_CACHE
    except Exception as e:
        logger.warning("embedding dim probe failed: %s", e)
    return None


def _embed(text_in: str, session: Session) -> list[float]:
    """复用服务器已有 embedding 服务（ollama bge-m3）。"""
    eng = session.get_bind()
    base = os.environ.get("DI_EMBEDDING_BASE_URL", "http://host.docker.internal:11434")
    model = os.environ.get("DI_EMBEDDING_MODEL", "bge-m3:latest")
    r = _requests.post(f"{base}/api/embeddings",
                       json={"model": model, "prompt": text_in[:2000]}, timeout=30)
    r.raise_for_status()
    return r.json()["embedding"]


def mark_stale_for_document(s: Session, document_id: str):
    rows = s.execute(select(DiScopeIndex).where(DiScopeIndex.document_id == document_id)).scalars().all()
    for r in rows:
        r.status = "STALE"
    s.commit()


def build_pending(s: Session, batch_size: int | None = None) -> dict:
    """增量重建：STALE/PENDING 的摘要与典型问题向量（仅已发布 Profile）。

    单次最多 batch_size 篇文档，失败标记 FAILED 不阻塞其余。
    """
    batch = batch_size or config.DI_INDEX_BATCH_SIZE
    stats = {"built": 0, "failed": 0, "skipped": 0}
    dim = embedding_dim(s)
    if dim is None or not config.DI_VECTOR_ENABLED:
        stats["skipped"] = -1  # embedding 服务不可用，A/B 通道仍可用
        return stats

    profs = s.execute(select(DiProfile).where(
        DiProfile.status == "PUBLISHED", DiProfile.published_payload.isnot(None))).scalars().all()
    doc_ids = [p.document_id for p in profs][:batch]
    for document_id in doc_ids:
        prof = next(p for p in profs if p.document_id == document_id)
        rev = (prof.published_payload or {}).get("identity", {}).get("source_revision", "")
        try:
            # 摘要向量
            summary = (prof.published_payload or {}).get("summary") or ""
            if summary.strip():
                _upsert_vector(s, kind="summary", ref_id=document_id, document_id=document_id,
                               text_used=summary, embedding=_embed(summary, s),
                               source_revision=rev, dim=dim)
            # 典型问题向量（仅启用且已确认的）
            qs = s.execute(select(DiExampleQuestion).where(
                DiExampleQuestion.document_id == document_id,
                DiExampleQuestion.enabled == True,  # noqa: E712
                DiExampleQuestion.review_status == "CONFIRMED")).scalars().all()
            for q in qs:
                _upsert_vector(s, kind="question", ref_id=q.id, document_id=document_id,
                               text_used=q.question, embedding=_embed(q.question, s),
                               source_revision=rev, dim=dim)
            stats["built"] += 1
        except Exception as e:
            logger.warning("index build failed for %s: %s", document_id, e)
            s.execute(text("UPDATE di_scope_index SET status='FAILED' WHERE document_id=:d"),
                      {"d": document_id})
            s.commit()
            stats["failed"] += 1
    return stats


def _upsert_vector(s: Session, kind: str, ref_id: str, document_id: str,
                   text_used: str, embedding: list[float], source_revision: str, dim: int):
    from sqlalchemy import delete
    s.execute(delete(DiScopeIndex).where(DiScopeIndex.kind == kind, DiScopeIndex.ref_id == ref_id))
    row = DiScopeIndex(kind=kind, ref_id=ref_id, document_id=document_id,
                       text_used=text_used[:500], source_revision=source_revision,
                       status="READY", updated_at=_now())
    setattr(row, "embedding", embedding)
    s.add(row)
    s.commit()


def is_index_ready(s: Session) -> bool:
    """存在任一 READY 摘要向量即可用（C/D 通道可用性）。"""
    row = s.execute(select(DiScopeIndex).where(
        DiScopeIndex.kind == "summary", DiScopeIndex.status == "READY").limit(1)).scalar_one_or_none()
    return row is not None
